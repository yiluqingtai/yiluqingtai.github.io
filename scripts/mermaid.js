hexo.extend.injector.register('head_end', () => {
    return `
    <style>
        .mermaid {
            background: #fff !important;
            display: flex;
            justify-content: center;
            padding: 20px;
            border-radius: 8px;
            margin: 20px 0;
            line-height: 1.2 !important;
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Arial, sans-serif !important;
            overflow-x: auto;
        }
        .mermaid svg {
            max-width: 100% !important;
            height: auto;
        }
    </style>
    `;
});

hexo.extend.injector.register('body_end', () => {
    return `
    <script>
    (function() {
        const MERMAID_CDN = 'https://cdn.jsdelivr.net/npm/mermaid@10.9.1/dist/mermaid.min.js';
        const mermaidKeywords = [
            'graph ', 'flowchart ', 'sequenceDiagram', 'gantt',
            'classDiagram', 'stateDiagram', 'pie', 'erDiagram',
            'journey', 'mindmap', 'timeline', 'gitGraph',
            'quadrantChart', 'xychart-beta'
        ];
        let mermaidLoading = null;

        function collectMermaidBlocks() {
            const blocks = document.querySelectorAll('.highlight');
            const matched = [];
            blocks.forEach(block => {
                const codeElement = block.querySelector('.code');
                if (!codeElement) return;
                const rawCode = codeElement.innerText.trim();
                const hasMermaidClass = block.classList.contains('mermaid') || block.classList.contains('language-mermaid');
                const hasKeyword = mermaidKeywords.some(kw => rawCode.startsWith(kw));
                if (hasMermaidClass || hasKeyword) {
                    matched.push({ block, rawCode });
                }
            });
            return matched;
        }

        function loadMermaid() {
            if (window.mermaid) return Promise.resolve(window.mermaid);
            if (mermaidLoading) return mermaidLoading;
            mermaidLoading = new Promise((resolve, reject) => {
                const script = document.createElement('script');
                script.src = MERMAID_CDN;
                script.async = true;
                script.onload = () => resolve(window.mermaid);
                script.onerror = reject;
                document.body.appendChild(script);
            });
            return mermaidLoading;
        }

        function renderMermaid() {
            const matched = collectMermaidBlocks();
            if (matched.length === 0) return;

            matched.forEach(({ block, rawCode }) => {
                const container = document.createElement('div');
                container.className = 'mermaid';
                container.textContent = rawCode;
                block.parentNode.insertBefore(container, block);
                block.remove();
            });

            loadMermaid().then(mermaid => {
                if (!mermaid) return;
                mermaid.initialize({
                    startOnLoad: false,
                    theme: 'default',
                    securityLevel: 'loose',
                    flowchart: {
                        htmlLabels: false,
                        useMaxWidth: true
                    }
                });
                mermaid.run();
            }).catch(err => {
                console.error('[mermaid] Failed to load library:', err);
            });
        }

        if (document.readyState === 'loading') {
            document.addEventListener('DOMContentLoaded', renderMermaid);
        } else {
            renderMermaid();
        }
        document.addEventListener('pjax:success', renderMermaid);
    })();
    </script>
    `;
});
