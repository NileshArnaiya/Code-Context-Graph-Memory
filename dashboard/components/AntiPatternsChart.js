'use client';

const PATTERN_LABELS = {
    HARDCODED_SECRET: 'Hardcoded Secrets',
    SQL_INJECTION: 'SQL Injection',
    NO_ERROR_HANDLING: 'Missing Error Handling',
    GENERIC_NAME: 'Generic Names',
    INCOMPLETE_CODE: 'TODO / FIXME',
    MISSING_EDGE_CASES: 'Missing Edge Cases',
    SECURITY_VULNERABILITY: 'Security Issues',
};

const PATTERN_ICONS = {
    HARDCODED_SECRET: '🔑',
    SQL_INJECTION: '💉',
    NO_ERROR_HANDLING: '⚡',
    GENERIC_NAME: '📝',
    INCOMPLETE_CODE: '🚧',
    MISSING_EDGE_CASES: '🧩',
    SECURITY_VULNERABILITY: '🛡️',
};

export default function AntiPatternsChart({ patterns }) {
    if (!patterns || Object.keys(patterns).length === 0) {
        return (
            <div className="card">
                <div className="card-title"><span className="icon">🎯</span> ANTI-PATTERNS</div>
                <div className="empty">
                    <div className="empty-icon">🎉</div>
                    <div className="empty-text">No anti-patterns detected</div>
                </div>
            </div>
        );
    }

    const entries = Object.entries(patterns).sort((a, b) => b[1] - a[1]);
    const maxCount = Math.max(...entries.map(([, v]) => v), 1);

    return (
        <div className="card">
            <div className="card-title"><span className="icon">🎯</span> ANTI-PATTERNS DETECTED</div>
            <div className="pattern-list">
                {entries.map(([type, count]) => (
                    <div className="pattern-item" key={type}>
                        <div className="pattern-label">
                            {PATTERN_ICONS[type] || '⚠️'} {PATTERN_LABELS[type] || type}
                        </div>
                        <div className="pattern-bar-track">
                            <div
                                className="pattern-bar-fill"
                                style={{ width: `${(count / maxCount) * 100}%` }}
                            />
                        </div>
                        <div className="pattern-count">{count}</div>
                    </div>
                ))}
            </div>
        </div>
    );
}
