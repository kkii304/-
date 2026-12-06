from app.classification import classify_document, detect_topic_conflicts, normalize_topic_key


def test_topic_key_merges_format_and_version_suffixes():
    assert normalize_topic_key("项目计划.docx") == normalize_topic_key("项目计划.pptx")
    assert normalize_topic_key("预算-v2.pdf") == "预算"
    assert normalize_topic_key("课程笔记（终版）.md") == "课程笔记"
    assert normalize_topic_key("2025年差旅管理办法.md") == normalize_topic_key(
        "2026年差旅管理办法.md"
    )


def test_document_classification_extracts_category_tags_and_summary():
    result = classify_document(
        "差旅制度.md",
        "差旅报销制度规定住宿标准。员工出差需要提交申请。",
    )
    assert result.category in {"企业制度", "财务数据"}
    assert result.summary
    assert result.tags


def test_detect_topic_conflicts_for_changed_numbers():
    conflicts = detect_topic_conflicts(
        [
            {
                "name": "2025制度.md",
                "text": "一线城市住宿标准为每人每晚不超过500元。报销在10个工作日内提交。",
            },
            {
                "name": "2026制度.md",
                "text": "一线城市住宿标准为每人每晚不超过650元。报销在15个工作日内提交。",
            },
        ]
    )
    assert conflicts
    assert any("500" in item["left_text"] + item["right_text"] for item in conflicts)
