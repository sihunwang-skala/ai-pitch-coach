package com.captainq.coach.script;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import org.apache.poi.xwpf.usermodel.XWPFDocument;
import org.junit.jupiter.api.Test;

import java.io.ByteArrayOutputStream;
import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class ScriptFileReaderTest {

    private final ScriptFileReader reader = new ScriptFileReader();

    @org.junit.jupiter.api.io.TempDir java.nio.file.Path dir;

    private String read(String name, byte[] content) {
        try {
            return reader.read(name, java.nio.file.Files.write(dir.resolve("script"), content));
        } catch (java.io.IOException e) {
            throw new java.io.UncheckedIOException(e);
        }
    }

    @Test
    void txt는_UTF8로_읽고_BOM은_뺌() {
        byte[] content = ("﻿[슬라이드 1]\n안녕하십니까").getBytes(StandardCharsets.UTF_8);
        assertThat(read("대본.txt", content)).isEqualTo("[슬라이드 1]\n안녕하십니까");
    }

    @Test
    void UTF8이_아니면_MS949로_읽음() {
        byte[] content = "안녕하십니까".getBytes(Charset.forName("MS949"));
        assertThat(read("대본.TXT", content)).isEqualTo("안녕하십니까");
    }

    @Test
    void docx는_문단을_줄로_이음() throws Exception {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        try (XWPFDocument document = new XWPFDocument()) {
            document.createParagraph().createRun().setText("[1장]");
            document.createParagraph().createRun().setText("첫 장입니다");
            document.write(out);
        }
        assertThat(read("대본.docx", out.toByteArray())).isEqualTo("[1장]\n첫 장입니다");
    }

    @Test
    void 모르는_형식은_SCRIPT_IMPORT_UNSUPPORTED() {
        assertThatThrownBy(() -> read("대본.hwp", new byte[] {1}))
                .isInstanceOfSatisfying(BusinessException.class,
                        e -> assertThat(e.getErrorCode()).isEqualTo(ErrorCode.SCRIPT_IMPORT_UNSUPPORTED));
    }

    @Test
    void 망가진_docx는_DOCUMENT_BROKEN() {
        assertThatThrownBy(() -> read("대본.docx", new byte[] {1, 2, 3}))
                .isInstanceOfSatisfying(BusinessException.class,
                        e -> assertThat(e.getErrorCode()).isEqualTo(ErrorCode.DOCUMENT_BROKEN));
    }
}
