"""Application styling and theme constants for FindFunding."""

from __future__ import annotations

APP_STYLESHEET = """
QMainWindow, QDialog {
    background-color: #f4f6f9;
    color: #0f172a;
    font-family: "Inter", "Segoe UI", "Helvetica Neue", Arial, sans-serif;
    font-size: 13px;
}

QWidget#HeaderCard {
    background-color: #ffffff;
    border-bottom: 1px solid #dbe2ea;
}

QLabel#AppTitle {
    font-size: 20px;
    font-weight: 700;
    color: #0f172a;
    letter-spacing: -0.3px;
}

QLabel#AppSubtitle {
    font-size: 12px;
    color: #64748b;
}

QLineEdit#KeywordInput {
    background-color: #ffffff;
    border: 1.5px solid #cbd5e1;
    border-radius: 8px;
    padding: 9px 14px;
    font-size: 14px;
    color: #0f172a;
    selection-background-color: #bfdbfe;
}

QLineEdit#KeywordInput:focus {
    border-color: #1d4ed8;
}

QLineEdit#FilterInput, QLineEdit#ApiKeyInput {
    background-color: #ffffff;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    padding: 5px 10px;
    color: #0f172a;
}

QLineEdit#FilterInput:focus, QLineEdit#ApiKeyInput:focus {
    border-color: #1d4ed8;
}

QPushButton#SearchButton {
    background-color: #1d4ed8;
    color: #ffffff;
    border: none;
    border-radius: 8px;
    padding: 9px 22px;
    font-size: 14px;
    font-weight: 600;
}

QPushButton#SearchButton:hover {
    background-color: #1e40af;
}

QPushButton#SearchButton:pressed {
    background-color: #1e3a8a;
}

QPushButton#SearchButton:disabled {
    background-color: #93c5fd;
    color: #f8fafc;
}

QPushButton#PrimaryActionButton {
    background-color: #0f766e;
    color: #ffffff;
    border: none;
    border-radius: 6px;
    padding: 7px 14px;
    font-weight: 600;
}

QPushButton#PrimaryActionButton:hover {
    background-color: #115e59;
}

QPushButton#SecondaryButton {
    background-color: #ffffff;
    color: #1e293b;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    padding: 6px 12px;
    font-weight: 500;
}

QPushButton#SecondaryButton:hover {
    background-color: #f1f5f9;
    border-color: #94a3b8;
}

QPushButton#SecondaryButton:disabled {
    color: #94a3b8;
    background-color: #f8fafc;
}

QComboBox, QSpinBox {
    background-color: #ffffff;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    padding: 4px 10px;
    color: #0f172a;
    min-height: 22px;
}

QComboBox:focus, QSpinBox:focus {
    border-color: #1d4ed8;
}

QCheckBox {
    spacing: 6px;
    color: #1e293b;
    font-weight: 500;
}

QFrame#NoticeBanner {
    background-color: #fffbeb;
    border: 1px solid #fcd34d;
    border-radius: 8px;
}

QLabel#NoticeText {
    color: #92400e;
    font-size: 12.5px;
}

QTableView#ResultsTable {
    background-color: #ffffff;
    alternate-background-color: #f8fafc;
    border: 1px solid #dbe2ea;
    border-radius: 8px;
    gridline-color: #eef2f6;
    selection-background-color: #dbeafe;
    selection-color: #0f172a;
    outline: none;
}

QTableView#ResultsTable::item {
    padding: 6px 8px;
}

QHeaderView::section {
    background-color: #f1f5f9;
    color: #334155;
    font-weight: 600;
    font-size: 12px;
    padding: 7px 8px;
    border: none;
    border-bottom: 1px solid #dbe2ea;
    border-right: 1px solid #e2e8f0;
}

QHeaderView::section:hover {
    background-color: #e2e8f0;
}

QWidget#DetailContainer {
    background-color: #ffffff;
    border: 1px solid #dbe2ea;
    border-radius: 8px;
}

QFrame#FundingBox {
    background-color: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 6px;
}

QLabel#DetailTitle {
    font-size: 16px;
    font-weight: 700;
    color: #0f172a;
}

QLabel#SectionHeading {
    font-size: 12px;
    font-weight: 700;
    color: #475569;
    text-transform: uppercase;
    letter-spacing: 0.5px;
}

QLabel#SourcePillGrants {
    background-color: #dbeafe;
    color: #1e40af;
    border-radius: 4px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 700;
}

QLabel#SourcePillSam {
    background-color: #e0e7ff;
    color: #3730a3;
    border-radius: 4px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 700;
}

QLabel#StatusPill {
    background-color: #ecfdf5;
    color: #065f46;
    border-radius: 4px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 600;
}

QTextBrowser#DetailText {
    background-color: #ffffff;
    border: none;
    color: #1e293b;
    font-size: 13px;
}

QStatusBar {
    background-color: #ffffff;
    border-top: 1px solid #dbe2ea;
    color: #475569;
    font-size: 12px;
}

QProgressBar {
    border: 1px solid #cbd5e1;
    border-radius: 4px;
    background-color: #f1f5f9;
    max-height: 12px;
}

QProgressBar::chunk {
    background-color: #1d4ed8;
    border-radius: 3px;
}
"""
