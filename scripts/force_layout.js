hexo.extend.injector.register('head_end', () => {
    return `
    <style>
        /* 1. 仅在宽屏（三栏同时展示）调整容器宽度和列宽，保留移动端/平板响应式布局 */
        @media screen and (min-width: 1216px) {
            .container {
                max-width: 1440px !important;
                width: 95% !important;
            }
            .column.column-main.is-6-widescreen {
                flex: none !important;
                width: 60% !important;
            }
            .column.column-left.is-3-widescreen,
            .column.column-right.is-3-widescreen {
                flex: none !important;
                width: 20% !important;
            }
        }

        /* 2. 目录滚动核心修复 */
        .widget[data-type="toc"] .card-content,
        .widget.toc .card-content {
            max-height: 70vh !important;
            overflow-y: auto !important;
            display: block !important;
        }

        /* 3. 美化目录滚动条 */
        .widget[data-type="toc"] .card-content::-webkit-scrollbar {
            width: 4px;
        }
        .widget[data-type="toc"] .card-content::-webkit-scrollbar-thumb {
            background: #dbdbdb;
            border-radius: 10px;
        }

        /* 4. 侧边栏 sticky 高度保护 */
        .column-left, .column-right {
            align-self: flex-start;
            height: auto;
        }
    </style>
    `;
});
