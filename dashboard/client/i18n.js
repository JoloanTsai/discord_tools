import i18next from 'i18next';

i18next.init({
    lng: localStorage.getItem('appLang') || 'zh-TW',
    fallbackLng: 'en',
    resources: {
        'zh-TW': {
            translation: {
                "lang_label": "繁體中文",
                "preview_user": "預覽使用者",
                "preview_server": "預覽伺服器",
                "loading_channels": "載入頻道中…",
                "load_failed": "載入失敗",
                "fail_load_settings": "無法載入設定",
                "saving": "儲存中…",
                "save_success": "✓ 設定已儲存",
                "save_failed": "儲存失敗",
                "save_settings": "儲存設定",
                "loading_usage": "載入中…",
                "fail_load_usage": "無法載入",
                "messages_stored": "儲存訊息數",
                "rag_queries_today": "今日查詢次數",
                "summaries_generated": "摘要生成次數",
            }
        },
        'en': {
            translation: {
                "lang_label": "English",
                "preview_user": "Preview User",
                "preview_server": "Preview Server",
                "loading_channels": "Loading channels...",
                "load_failed": "Load failed",
                "fail_load_settings": "Failed to load settings",
                "saving": "Saving...",
                "save_success": "✓ Settings saved",
                "save_failed": "Save failed",
                "save_settings": "Save Settings",
                "loading_usage": "Loading...",
                "fail_load_usage": "Failed to load",
                "messages_stored": "Messages Stored",
                "rag_queries_today": "RAG Queries Today",
                "summaries_generated": "Summaries Generated",
            }
        },
        'ja': {
            translation: {
                "lang_label": "日本語",
                "preview_user": "プレビューユーザー",
                "preview_server": "プレビューサーバー",
                "loading_channels": "チャンネル読み込み中...",
                "load_failed": "読み込みに失敗しました",
                "fail_load_settings": "設定の読み込みに失敗しました",
                "saving": "保存中...",
                "save_success": "✓ 設定を保存しました",
                "save_failed": "保存に失敗しました",
                "save_settings": "設定を保存",
                "loading_usage": "読み込み中...",
                "fail_load_usage": "読み込み失敗",
                "messages_stored": "保存されたメッセージ",
                "rag_queries_today": "今日のRAGクエリ",
                "summaries_generated": "生成された要約",
            }
        }
    }
});

export default i18next;
