package com.example.demo;

import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class DocumentService {
    private final RenderClient renderClient;

    public DocumentService(RenderClient renderClient) {
        this.renderClient = renderClient;
    }

    @Transactional
    public Preview saveDocument(Document document) {
        return renderClient.render(document);
    }
}
