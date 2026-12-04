package com.captainq.coach.document;

import com.captainq.coach.BackendApplication;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.script.ScriptFileReader;
import com.captainq.coach.script.SlideContent;
import com.captainq.coach.script.SlideTextReader;
import org.springframework.boot.system.ApplicationHome;
import org.springframework.util.FileSystemUtils;
import tools.jackson.databind.json.JsonMapper;

import java.io.File;
import java.io.IOException;
import java.net.URLClassLoader;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.FileVisitResult;
import java.nio.file.NoSuchFileException;
import java.nio.file.SimpleFileVisitor;
import java.nio.file.attribute.BasicFileAttributes;
import java.nio.file.Path;
import java.time.Duration;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.concurrent.TimeUnit;
import java.util.function.Supplier;
import java.util.regex.Pattern;
import java.util.zip.ZipFile;

public final class DocumentWorker {
    public static final int MAX_PAGES = 2000;
    public static final int MAX_SCRIPT_BYTES = 50 * 1024 * 1024;
    private static final int MIB = 1024 * 1024;
    private static final int MAX_RESULT_BYTES = 8 * MIB;
    private static final JsonMapper JSON = JsonMapper.builder().build();
    static final DocumentWorkQueue QUEUE = new DocumentWorkQueue();

    private DocumentWorker() {}

    /** Claim the worker before staging a private input file, also for synchronous uploads and script reads. */
    public static <T> T admitted(Supplier<T> action) {
        return QUEUE.foreground(action);
    }

    public static Integer count(String name, Path input) {
        return run("count", name, input, List.of(), dir -> result(dir, Integer.class));
    }

    public static List<SlideContent> slides(String name, Path input) {
        return run("slides", name, input, List.of(), dir -> List.of(result(dir, SlideContent[].class)));
    }

    public static String script(String name, Path input) {
        return run("script", name, input, List.of(), dir -> result(dir, String.class));
    }

    static int preview(String name, Path input, Integer pages, SlidePreviewProperties props, SlidePreviewRenderer.PageSink sink) {
        var options = List.of(props.soffice(), Long.toString(props.timeout().toMillis()), Integer.toString(props.width()),
                Float.toString(props.quality()), Integer.toString(props.maxPages()), String.valueOf(pages));
        try {
            return run("preview", name, input, options, dir -> {
                int count = result(dir, Integer.class);
                if (count < 1 || count > Math.min(props.maxPages(), MAX_PAGES)) throw new IOException("page count");
                for (int page = 1; page <= count; page++) {
                    QUEUE.yieldToForeground();
                    Path jpeg = dir.resolve(page + ".jpg");
                    checkFile(jpeg, MAX_RESULT_BYTES);
                    sink.accept(page, Files.readAllBytes(jpeg));
                }
                return count;
            });
        } catch (BusinessException e) {
            if (e.getErrorCode() == ErrorCode.DOCUMENT_PROCESSING_BUSY) throw e;
            throw new SlidePreviewRenderer.SlidePreviewException("장표 그림을 변환하지 못함");
        } catch (SlidePreviewRenderer.SlidePreviewException e) {
            throw e;
        } catch (RuntimeException e) {
            throw new SlidePreviewRenderer.SlidePreviewException("장표 그림을 저장하거나 변환하지 못함");
        }
    }

    private interface ReadResult<T> {
        T read(Path dir) throws IOException;
    }

    private static <T> T result(Path dir, Class<T> type) throws IOException {
        Path file = dir.resolve("result.json");
        checkFile(file, MAX_RESULT_BYTES);
        return JSON.readValue(file.toFile(), type);
    }

    private static void checkFile(Path file, int maxBytes) throws IOException {
        if (!Files.isRegularFile(file, LinkOption.NOFOLLOW_LINKS) || Files.size(file) > maxBytes) {
            throw new IOException("document output exceeded limit");
        }
    }

    private static <T> T run(String job, String name, Path input, List<String> options, ReadResult<T> read) {
        String suffix = extension(name);
        return admitted(() -> {
            Path dir = null;
            Process child = null;
            try {
                dir = Files.createTempDirectory("captainq-worker-");
                var command = command(dir);
                command.addAll(List.of("--document-worker", job, suffix, input.toAbsolutePath().toString()));
                command.addAll(options);
                ProcessBuilder builder = new ProcessBuilder(command).directory(dir.toFile());
                var env = builder.environment();
                String path = env.getOrDefault("PATH", "/usr/bin:/bin");
                env.clear();
                env.put("PATH", path);
                env.put("HOME", dir.toString());
                env.put("TMPDIR", dir.toString());
                env.put("LANG", "C.UTF-8");
                child = builder.redirectOutput(ProcessBuilder.Redirect.DISCARD)
                        .redirectError(ProcessBuilder.Redirect.DISCARD).start();
                long deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(90);
                while (!child.waitFor(500, TimeUnit.MILLISECONDS)) {
                    QUEUE.yieldToForeground();
                    if (System.nanoTime() > deadline) throw new IOException("document deadline");
                    checkWorkDir(dir);
                }
                switch (child.exitValue()) {
                    case 0 -> { return read.read(dir); }
                    case 2 -> throw new BusinessException(ErrorCode.SCRIPT_IMPORT_UNSUPPORTED);
                    case 3 -> throw new SlidePreviewRenderer.SlidePreviewException("LibreOffice 시간 초과");
                    default -> throw new BusinessException(ErrorCode.DOCUMENT_BROKEN);
                }
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
                throw new BusinessException(ErrorCode.DOCUMENT_PROCESSING_BUSY);
            } catch (IOException e) {
                throw new BusinessException(ErrorCode.DOCUMENT_BROKEN);
            } finally {
                if (child != null && child.isAlive()) {
                    child.descendants().forEach(ProcessHandle::destroyForcibly);
                    child.destroyForcibly();
                    // waitFor was interrupted on shutdown; give the killed worker time to release its files.
                    boolean interrupted = Thread.interrupted();
                    try { child.onExit().get(5, TimeUnit.SECONDS); }
                    catch (InterruptedException e) { Thread.currentThread().interrupt(); }
                    catch (java.util.concurrent.ExecutionException | java.util.concurrent.TimeoutException ignored) {}
                    finally { if (interrupted) Thread.currentThread().interrupt(); }
                }
                if (dir != null) FileSystemUtils.deleteRecursively(dir.toFile());
            }
        });
    }

    private static void checkWorkDir(Path dir) throws IOException {
        Files.walkFileTree(dir, new SimpleFileVisitor<>() {
            long bytes;
            int entries;

            @Override
            public FileVisitResult visitFile(Path file, BasicFileAttributes attributes) throws IOException {
                bytes += attributes.size();
                if (++entries > 8192 || bytes > 640L * MIB) throw new IOException("worker disk limit");
                return FileVisitResult.CONTINUE;
            }

            @Override
            public FileVisitResult visitFileFailed(Path file, IOException e) throws IOException {
                // LibreOffice creates and removes temporary files during conversion.
                if (e instanceof NoSuchFileException) return FileVisitResult.CONTINUE;
                throw e;
            }
        });
    }

    private static ArrayList<String> command(Path directory) throws IOException {
        var command = new ArrayList<String>();
        if (System.getProperty("os.name").toLowerCase(Locale.ROOT).contains("linux")) {
            command.addAll(List.of("/usr/bin/prlimit", "--cpu=85", "--fsize=335544320", "--as=2147483648", "--"));
        }
        command.addAll(List.of(Path.of(System.getProperty("java.home"), "bin", "java").toString(),
                "-Xms16m", "-Xmx192m", "-Xss512k", "-XX:+UseSerialGC", "-XX:ActiveProcessorCount=1",
                "-XX:MaxMetaspaceSize=96m", "-XX:CompressedClassSpaceSize=48m", "-XX:ReservedCodeCacheSize=48m",
                "-XX:MaxDirectMemorySize=32m", "-Djava.awt.headless=true", "-Djava.io.tmpdir=" + directory));
        File source = new ApplicationHome(BackendApplication.class).getSource();
        if (source != null && source.isFile() && source.getName().endsWith(".jar")) {
            command.addAll(List.of("-jar", source.getAbsolutePath()));
        } else {
            Set<String> paths = new LinkedHashSet<>();
            for (String item : System.getProperty("java.class.path").split(Pattern.quote(File.pathSeparator))) {
                paths.add(Path.of(item).toAbsolutePath().toString());
            }
            // Gradle and IDE test workers expose project classes through a separate context loader.
            for (ClassLoader cl = Thread.currentThread().getContextClassLoader(); cl != null; cl = cl.getParent()) {
                if (cl instanceof URLClassLoader urls) {
                    for (var url : urls.getURLs()) {
                        if (url.getProtocol().equals("file")) {
                            try { paths.add(Path.of(url.toURI()).toString()); }
                            catch (java.net.URISyntaxException e) { throw new IOException(e); }
                        }
                    }
                }
            }
            command.addAll(List.of("-cp", String.join(File.pathSeparator, paths), BackendApplication.class.getName()));
        }
        return command;
    }

    private static String extension(String name) {
        if (name == null) return "";
        String lower = name.toLowerCase(Locale.ROOT);
        for (String ext : List.of(".pdf", ".pptx", ".docx", ".hwp", ".hwpx", ".txt", ".md")) {
            if (lower.endsWith(ext)) return ext;
        }
        return "";
    }

    /** Runs before Spring starts. Inputs are local paths selected by the parent, and output names are fixed. */
    public static int execute(String[] args) {
        try {
            String job = args[1];
            String suffix = args[2];
            Path input = Path.of(args[3]);
            if (Files.size(input) > ("script".equals(job) ? MAX_SCRIPT_BYTES : 300L * MIB)) return 1;
            if (suffix.equals(".docx") || suffix.equals(".pptx") || suffix.equals(".hwpx")) inspectPackage(input);
            Object value = switch (job) {
                case "count" -> {
                    Integer count = new DocumentPageCounter().parse(suffix, input);
                    if (count != null && (count < 0 || count > MAX_PAGES)) throw new IOException("page count");
                    yield count;
                }
                case "slides" -> new SlideTextReader().parse(suffix, input);
                case "script" -> {
                    String text = new ScriptFileReader().parse(suffix, Files.readAllBytes(input));
                    if (text.length() > 1_000_000 || text.lines().limit(25_001).count() > 25_000) {
                        throw new IOException("script text limit");
                    }
                    yield text;
                }
                case "preview" -> {
                    var props = new SlidePreviewProperties(args[4], Duration.ofMillis(Long.parseLong(args[5])),
                            Integer.parseInt(args[6]), Float.parseFloat(args[7]), Math.min(200, Integer.parseInt(args[8])));
                    Integer pages = "null".equals(args[9]) ? null : Integer.valueOf(args[9]);
                    long[] bytes = {0};
                    yield new SlidePreviewRenderer(props).parse(suffix, input, pages, (page, jpeg) -> {
                        bytes[0] += jpeg.length;
                        if (jpeg.length > MAX_RESULT_BYTES || bytes[0] > 64L * MIB) throw new IllegalStateException();
                        try { Files.write(Path.of(page + ".jpg"), jpeg); }
                        catch (IOException e) { throw new java.io.UncheckedIOException(e); }
                    });
                }
                default -> throw new IllegalArgumentException();
            };
            Path result = Path.of("result.json");
            JSON.writeValue(result.toFile(), value);
            checkFile(result, MAX_RESULT_BYTES);
            return 0;
        } catch (BusinessException e) {
            return e.getErrorCode() == ErrorCode.SCRIPT_IMPORT_UNSUPPORTED ? 2 : 1;
        } catch (SlidePreviewRenderer.SlidePreviewException e) {
            return e.getMessage().contains("시간 초과") ? 3 : 1;
        } catch (Exception e) {
            return 1;
        }
    }

    private static void inspectPackage(Path file) throws IOException {
        try (var zip = new ZipFile(file.toFile())) {
            if (zip.size() > 4096) throw new IOException("entry count");
            long expanded = 0;
            for (var entries = zip.entries(); entries.hasMoreElements();) {
                var entry = entries.nextElement();
                long size = entry.getSize();
                if (size < 0 || size > 300L * MIB) throw new IOException("entry size");
                if (entry.getName().toLowerCase(Locale.ROOT).endsWith(".xml") && size > 16L * MIB) {
                    throw new IOException("XML size");
                }
                expanded += size;
                if (expanded > 512L * MIB) throw new IOException("package size");
            }
        }
    }
}
