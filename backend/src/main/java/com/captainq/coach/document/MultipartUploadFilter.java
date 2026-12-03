package com.captainq.coach.document;

import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.global.exception.ErrorResponse;
import jakarta.servlet.AsyncEvent;
import jakarta.servlet.AsyncListener;
import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.core.Ordered;
import org.springframework.core.annotation.Order;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;
import tools.jackson.databind.json.JsonMapper;

import java.io.IOException;
import java.util.concurrent.Semaphore;

/** Before any servlet parameter or part access can spool a multipart body to disk. */
@Component
@Order(Ordered.HIGHEST_PRECEDENCE + 1)
public final class MultipartUploadFilter extends OncePerRequestFilter {
    private static final String SLOT = MultipartUploadFilter.class.getName() + ".slot";
    private final Semaphore uploads = new Semaphore(2);
    private final JsonMapper json;

    public MultipartUploadFilter(JsonMapper json) {
        this.json = json;
    }

    @Override
    protected boolean shouldNotFilter(HttpServletRequest request) {
        String type = request.getContentType();
        return type == null || !type.regionMatches(true, 0, "multipart/", 0, "multipart/".length());
    }

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response, FilterChain chain)
            throws ServletException, IOException {
        if (!uploads.tryAcquire()) {
            response.setStatus(ErrorCode.MULTIPART_UPLOAD_BUSY.getStatus().value());
            response.setContentType("application/json");
            response.setHeader("Retry-After", "2");
            json.writeValue(response.getOutputStream(), ErrorResponse.of(ErrorCode.MULTIPART_UPLOAD_BUSY));
            return;
        }
        request.setAttribute(SLOT, uploads);
        try {
            chain.doFilter(request, response);
        } finally {
            if (request.getAttribute(SLOT) != null) releaseWhenComplete(request);
        }
    }

    /** 분석 요청의 본문을 메모리로 읽은 뒤, 임시 파일까지 지운 다음에만 자리를 돌려준다. */
    public static void releaseConsumedParts(HttpServletRequest request) {
        if (!(request.getAttribute(SLOT) instanceof Semaphore slot)) return;
        try {
            for (var part : request.getParts()) part.delete();
        } catch (IOException | ServletException e) {
            throw new IllegalStateException("분석 요청의 임시 파일을 정리하지 못했습니다", e);
        }
        request.removeAttribute(SLOT);
        slot.release();
    }

    private void releaseWhenComplete(HttpServletRequest request) {
        if (request.isAsyncStarted()) {
            try {
                request.getAsyncContext().addListener(new AsyncListener() {
                    public void onComplete(AsyncEvent event) { uploads.release(); }
                    public void onStartAsync(AsyncEvent event) { event.getAsyncContext().addListener(this); }
                    public void onError(AsyncEvent event) {}
                    public void onTimeout(AsyncEvent event) {}
                });
                return;
            } catch (IllegalStateException alreadyComplete) {
                // The dispatch finished while the filter was returning.
            }
        }
        uploads.release();
    }
}
