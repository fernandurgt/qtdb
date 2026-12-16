package dev.qtdb.api;

import org.springframework.http.HttpStatus;
import org.springframework.http.ProblemDetail;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.method.annotation.MethodArgumentTypeMismatchException;

import jakarta.validation.ConstraintViolationException;
import java.net.URI;

/** RFC 7807 problem responses; no stack traces or internals leak to clients. */
@RestControllerAdvice
public class ApiExceptionHandler {

    @ExceptionHandler(ArtefactNotFoundException.class)
    ProblemDetail notFound(ArtefactNotFoundException ex) {
        ProblemDetail problem = ProblemDetail.forStatusAndDetail(
                HttpStatus.NOT_FOUND, ex.getMessage());
        problem.setType(URI.create("https://qtdb.dev/problems/not-found"));
        return problem;
    }

    @ExceptionHandler({ConstraintViolationException.class,
            MethodArgumentTypeMismatchException.class})
    ProblemDetail badRequest(Exception ex) {
        ProblemDetail problem = ProblemDetail.forStatusAndDetail(
                HttpStatus.BAD_REQUEST, "invalid request parameter");
        problem.setType(URI.create("https://qtdb.dev/problems/bad-request"));
        return problem;
    }
}
