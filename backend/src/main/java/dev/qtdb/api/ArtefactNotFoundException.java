package dev.qtdb.api;

public class ArtefactNotFoundException extends RuntimeException {
    public ArtefactNotFoundException(String message) {
        super(message);
    }
}
