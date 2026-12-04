package com.captainq.coach.document;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import org.apache.pdfbox.Loader;
import org.apache.pdfbox.io.IOUtils;
import org.apache.pdfbox.pdmodel.PDDocument;
import org.apache.poi.openxml4j.exceptions.InvalidFormatException;
import org.apache.poi.openxml4j.opc.OPCPackage;
import org.apache.poi.openxml4j.opc.PackageAccess;
import org.apache.poi.poifs.filesystem.DirectoryNode;
import org.apache.poi.poifs.filesystem.POIFSFileSystem;
import org.apache.poi.xslf.usermodel.XMLSlideShow;
import org.apache.poi.xslf.usermodel.XSLFSlide;
import org.apache.poi.xwpf.usermodel.XWPFDocument;
import org.openxmlformats.schemas.officeDocument.x2006.extendedProperties.CTProperties;
import org.springframework.stereotype.Component;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.Locale;
import java.util.regex.Pattern;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;

/**
 * 올린 문서의 쪽·장 수를 셈 (자료 올리기의 "올림 · 18장"). 11/11에 정한 대로 엔진을 부르지 않고 백엔드가 직접 셈.
 * 파일을 열 수 없으면(망가진 파일, 암호가 걸린 PDF) DOCUMENT_BROKEN → 업로드를 막아서 이전에 올린 파일이 그대로 남게 함.
 * 문서가 300MB까지라 파일 그대로 엶 (byte[]로 통째로 올리지 않음):
 *  - PDF: 파일에서 필요한 부분만 읽고, PDFBox가 쓰는 임시 저장도 메모리 대신 임시 파일
 *  - pptx·docx: zip을 파일로 열어 그림 등 안 쓰는 부분은 읽지 않음. 다만 POI는 슬라이드·본문 XML을 메모리에 펼쳐서
 *    XML이 아주 큰 파일은 여전히 메모리를 많이 쓸 수 있음
 */
@Component
public class DocumentPageCounter {

    private static final byte[] HWP_SIGNATURE = "HWP Document File".getBytes(StandardCharsets.US_ASCII);
    private static final byte[] HWPX_MIME = "application/hwp+zip".getBytes(StandardCharsets.US_ASCII);
    private static final Pattern HWP_SECTION = Pattern.compile("Section[0-9]+");
    private static final Pattern HWPX_SECTION = Pattern.compile("Contents/section[0-9]+\\.xml");

    /**
     * 쪽·장 수. 셀 수 없으면 null (docx는 Word가 저장할 때 적어 둔 쪽 수만 알 수 있어서 없을 수 있음).
     * pptx는 숨긴 슬라이드를 빼고 셈 — 엔진도 숨긴 슬라이드를 빼고 장 번호를 매김
     */
    public Integer count(String fileName, Path content) {
        return DocumentWorker.count(fileName, content);
    }

    Integer parse(String fileName, Path content) {
        String lowerName = fileName.toLowerCase(Locale.ROOT);
        try {
            if (lowerName.endsWith(".pdf")) {
                return countPdfPages(content);
            }
            if (lowerName.endsWith(".pptx")) {
                return countVisibleSlides(content);
            }
            if (lowerName.endsWith(".docx")) {
                return readDocxPages(content);
            }
            if (lowerName.endsWith(".hwp") || lowerName.endsWith(".hwpx")) {
                validateHangulDocument(content);
            }
        } catch (IOException | InvalidFormatException | RuntimeException e) { // POI는 망가진 zip·XML을 RuntimeException으로도 던짐
            throw new BusinessException(ErrorCode.DOCUMENT_BROKEN);
        }
        return null; // .hwp·.hwpx — 쪽 수를 셀 수 없어서 null ("올림"만 보임). 글은 엔진이 뽑음
    }

    private void validateHangulDocument(Path content) throws IOException {
        byte[] signature;
        try (var file = Files.newInputStream(content)) {
            signature = file.readNBytes(4);
        }
        if (signature.length >= 2 && signature[0] == 'P' && signature[1] == 'K') {
            validateHwpx(content);
        } else if (Arrays.equals(signature, new byte[]{(byte) 0xD0, (byte) 0xCF, 0x11, (byte) 0xE0})) {
            validateHwp(content);
        } else {
            throw new IOException("Unrecognized HWP or HWPX container");
        }
    }

    private void validateHwp(Path content) throws IOException {
        try (POIFSFileSystem filesystem = new POIFSFileSystem(content.toFile(), true)) {
            DirectoryNode root = filesystem.getRoot();
            try (var header = root.createDocumentInputStream("FileHeader")) {
                byte[] prefix = header.readNBytes(40);
                // 암호(0x02), 배포용(0x04)은 엔진에서도 읽을 수 없다.
                if (prefix.length != 40 || !Arrays.equals(prefix, 0, HWP_SIGNATURE.length,
                        HWP_SIGNATURE, 0, HWP_SIGNATURE.length) || (prefix[36] & 0x06) != 0) {
                    throw new IOException("Invalid or unsupported HWP header");
                }
            }
            if (!(root.getEntry("BodyText") instanceof DirectoryNode body)
                    || body.getEntryNames().stream().noneMatch(name -> HWP_SECTION.matcher(name).matches() && isDocument(body, name))) {
                throw new IOException("Missing HWP body");
            }
        }
    }

    private boolean isDocument(DirectoryNode directory, String name) {
        try {
            return directory.getEntry(name).isDocumentEntry();
        } catch (IOException e) {
            return false;
        }
    }

    private void validateHwpx(Path content) throws IOException {
        DocumentWorker.inspectPackage(content);
        try (ZipFile archive = new ZipFile(content.toFile())) {
            ZipEntry mime = archive.getEntry("mimetype");
            if (mime == null || mime.getSize() != HWPX_MIME.length
                    || archive.stream().noneMatch(entry -> !entry.isDirectory() && entry.getSize() > 0
                            && HWPX_SECTION.matcher(entry.getName()).matches())) {
                throw new IOException("Missing HWPX media type or document body");
            }
            try (var mimeStream = archive.getInputStream(mime)) {
                if (!Arrays.equals(mimeStream.readNBytes(HWPX_MIME.length + 1), HWPX_MIME)) {
                    throw new IOException("Invalid HWPX media type");
                }
            }
        }
    }

    private Integer countPdfPages(Path content) throws IOException {
        try (PDDocument pdf = Loader.loadPDF(content.toFile(), IOUtils.createTempFileOnlyStreamCache())) {
            return pdf.getNumberOfPages();
        }
    }

    private Integer countVisibleSlides(Path content) throws IOException, InvalidFormatException {
        OPCPackage officePackage = OPCPackage.open(content.toFile(), PackageAccess.READ);
        try {
            XMLSlideShow slideShow = new XMLSlideShow(officePackage);
            int visible = 0;
            for (XSLFSlide slide : slideShow.getSlides()) {
                if (!slide.isHidden()) {
                    visible += 1;
                }
            }
            return visible;
        } finally {
            officePackage.revert(); // 읽기 전용으로 연 파일은 close(저장) 대신 revert로 닫음
        }
    }

    private Integer readDocxPages(Path content) throws IOException, InvalidFormatException {
        OPCPackage officePackage = OPCPackage.open(content.toFile(), PackageAccess.READ);
        try {
            XWPFDocument docx = new XWPFDocument(officePackage);
            CTProperties properties = docx.getProperties().getExtendedProperties().getUnderlyingProperties();
            if (!properties.isSetPages() || properties.getPages() <= 0) {
                return null;
            }
            return properties.getPages();
        } finally {
            officePackage.revert();
        }
    }
}
