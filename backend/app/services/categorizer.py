"""
Rule-first auto-categorizer for interview experience round types and topics.
Runs strictly over scrubbed text (never raw PII).
"""
from __future__ import annotations

import re

ROUND_TYPE_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("OA", ("online assessment", "coding test", "hackerrank", "codility", "mcq", "aptitude", "oa")),
    ("System Design", ("system design", "lld", "hld", "scalability", "architecture", "sharding", "load balancer")),
    ("Managerial", ("manager", "managerial", "bar raiser", "hiring manager")),
    ("HR", ("hr", "behavioral", "behavioural", "culture fit", "conflict", "strengths", "weaknesses")),
    ("Technical", ("technical", "dsa", "coding", "whiteboard", "algorithms", "sql", "debugging")),
]

TOPIC_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("Arrays", ("array", "two pointer", "sliding window", "subarray")),
    ("Graphs", ("graph", "bfs", "dfs", "dijkstra", "topological", "shortest path")),
    ("Dynamic Programming", ("dynamic programming", "dp", "knapsack", "memoization")),
    ("Trees", ("tree", "bst", "binary tree", "trie", "heap")),
    ("SQL Joins", ("sql", "join", "index", "normalization", "acid", "transaction", "postgres")),
    ("System Design", ("system design", "cache", "caching", "redis", "queue", "kafka", "rate limit")),
    ("Concurrency", ("thread", "mutex", "deadlock", "concurrency", "async", "semaphore")),
    ("REST APIs", ("rest", "api", "http", "jwt", "fastapi", "oauth", "microservice")),
    ("TCP/IP", ("tcp", "udp", "dns", "http", "tls", "handshake", "packet")),
    ("Firewalls", ("firewall", "ids", "ips", "vpn", "zero trust")),
    ("OWASP Top 10", ("owasp", "xss", "sqli", "csrf", "vulnerability", "appsec")),
    ("RTOS Scheduling", ("rtos", "freertos", "interrupt", "isr", "uart", "spi", "i2c", "embedded")),
    ("Machine Learning", ("logistic regression", "random forest", "auc", "overfitting", "gradient")),
    ("Transformers", ("transformer", "attention", "llm", "rag", "embedding", "nlp")),
]


def normalize_round_type(raw_type: str, summary: str = "") -> str:
    combined = f"{raw_type} {summary}".lower()
    for canonical, keywords in ROUND_TYPE_RULES:
        for kw in keywords:
            if re.search(rf"\b{re.escape(kw)}\b", combined):
                return canonical
    return raw_type.strip() or "Technical"


def categorize_topics(scrubbed_text: str, existing_topics: list[str] | None = None) -> list[str]:
    """Extract canonical topics from scrubbed text and merge with scrubbed user-provided topics."""
    found: list[str] = []
    seen_lower: set[str] = set()

    for topic in existing_topics or []:
        t = topic.strip()
        if t and t.lower() not in seen_lower:
            seen_lower.add(t.lower())
            found.append(t)

    lower_text = scrubbed_text.lower()
    for canonical, keywords in TOPIC_RULES:
        if canonical.lower() in seen_lower:
            continue
        if any(re.search(rf"\b{re.escape(kw)}\b", lower_text) for kw in keywords):
            seen_lower.add(canonical.lower())
            found.append(canonical)

    return found
