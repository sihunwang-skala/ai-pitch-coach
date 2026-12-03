package com.captainq.coach.script;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.document.DocumentWorker;
import java.nio.file.Path;
import com.captainq.coach.global.exception.ErrorCode;
import org.apache.pdfbox.Loader;
import org.apache.pdfbox.pdmodel.PDDocument;
import org.apache.pdfbox.text.PDFTextStripper;
import org.apache.poi.xwpf.usermodel.XWPFDocument;
import org.apache.poi.xwpf.usermodel.XWPFParagraph;
import org.springframework.stereotype.Component;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.Charset;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.util.stream.Collectors;

/**
 * 올린 발표 대본 파일(txt·md·docx·pdf)에서 글만 읽음 (자료 올리기의 '발표 대본 (선택)', 12/3).
 * 글은 UTF-8로 읽고, 안 맞으면 한글 윈도 메모장 기본(MS949)으로 다시 읽음
 */
@Component
public class ScriptFileReader {

    public String read(String fileName, Path source) {
        return DocumentWorker.script(fileName, source);
    }

    public String parse(String fileName, byte[] content) {
        String lowerName = fileName == null ? "" : fileName.toLowerCase();
        try {
            if (lowerName.endsWith(".txt") || lowerName.endsWith(".md")) {
                return decodeText(content);
            }
            if (lowerName.endsWith(".docx")) {
                try (XWPFDocument document = new XWPFDocument(new ByteArrayInputStream(content))) {
                    return document.getParagraphs().stream()
                            .map(XWPFParagraph::getText)
                            .collect(Collectors.joining("\n"));
                }
            }
            if (lowerName.endsWith(".pdf")) {
                try (PDDocument document = Loader.loadPDF(content)) {
                    if (document.getNumberOfPages() > DocumentWorker.MAX_PAGES) throw new IOException("page count");
                    return new PDFTextStripper().getText(document);
                }
            }
        } catch (IOException | RuntimeException e) { // POI는 망가진 zip·XML을 RuntimeException으로도 던짐
            throw new BusinessException(ErrorCode.DOCUMENT_BROKEN);
        }
        throw new BusinessException(ErrorCode.SCRIPT_IMPORT_UNSUPPORTED);
    }

    private static String decodeText(byte[] content) {
        try {
            return strict(StandardCharsets.UTF_8, content);
        } catch (CharacterCodingException notUtf8) {
            try {
                return strict(Charset.forName("MS949"), content);
            } catch (CharacterCodingException e) {
                return new String(content, StandardCharsets.UTF_8); // 둘 다 아니면 깨진 글자는 대체 문자로
            }
        }
    }

    private static String strict(Charset charset, byte[] content) throws CharacterCodingException {
        String text = charset.newDecoder()
                .onMalformedInput(CodingErrorAction.REPORT)
                .onUnmappableCharacter(CodingErrorAction.REPORT)
                .decode(ByteBuffer.wrap(content))
                .toString();
        return text.startsWith("﻿") ? text.substring(1) : text; // BOM
    }
}
