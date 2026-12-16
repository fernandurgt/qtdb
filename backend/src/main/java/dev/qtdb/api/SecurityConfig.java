package dev.qtdb.api;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.web.filter.OncePerRequestFilter;
import org.springframework.web.servlet.config.annotation.CorsRegistry;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;

import java.io.IOException;
import java.util.Arrays;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * Data-security layer for the serving tier: restrictive CORS allowlist
 * (configurable, same-origin by default), security response headers, and a
 * simple per-IP token-window rate limit. No secrets in code; all knobs come
 * from environment-backed configuration.
 */
@Configuration
public class SecurityConfig implements WebMvcConfigurer {

    private final String[] corsOrigins;
    private final int rateLimitPerMinute;

    public SecurityConfig(
            @Value("${qtdb.cors-allowed-origins:}") String corsOrigins,
            @Value("${qtdb.rate-limit-per-minute:120}") int rateLimitPerMinute) {
        this.corsOrigins = corsOrigins.isBlank()
                ? new String[0]
                : Arrays.stream(corsOrigins.split(",")).map(String::trim)
                        .filter(s -> !s.isEmpty()).toArray(String[]::new);
        this.rateLimitPerMinute = rateLimitPerMinute;
    }

    @Override
    public void addCorsMappings(CorsRegistry registry) {
        if (corsOrigins.length > 0) {
            registry.addMapping("/api/**")
                    .allowedOrigins(corsOrigins)
                    .allowedMethods("GET")
                    .maxAge(3600);
        }
    }

    @Bean
    OncePerRequestFilter securityHeadersAndRateLimit() {
        Map<String, long[]> windows = new ConcurrentHashMap<>();
        Map<String, AtomicInteger> counts = new ConcurrentHashMap<>();
        return new OncePerRequestFilter() {
            @Override
            protected void doFilterInternal(HttpServletRequest request,
                                            HttpServletResponse response,
                                            FilterChain chain)
                    throws ServletException, IOException {
                response.setHeader("X-Content-Type-Options", "nosniff");
                response.setHeader("X-Frame-Options", "DENY");
                response.setHeader("Referrer-Policy", "no-referrer");
                response.setHeader("Content-Security-Policy", "default-src 'none'");

                String path = request.getRequestURI();
                if (path.startsWith("/api/")) {
                    String ip = request.getRemoteAddr();
                    long minute = System.currentTimeMillis() / 60_000L;
                    long[] window = windows.computeIfAbsent(ip, k -> new long[]{minute});
                    AtomicInteger count = counts.computeIfAbsent(ip, k -> new AtomicInteger());
                    synchronized (window) {
                        if (window[0] != minute) {
                            window[0] = minute;
                            count.set(0);
                        }
                    }
                    if (count.incrementAndGet() > rateLimitPerMinute) {
                        response.setStatus(429);
                        response.setHeader("Retry-After", "60");
                        response.setContentType("application/problem+json");
                        response.getWriter().write(
                                "{\"title\":\"Too Many Requests\",\"status\":429}");
                        return;
                    }
                }
                chain.doFilter(request, response);
            }
        };
    }
}
