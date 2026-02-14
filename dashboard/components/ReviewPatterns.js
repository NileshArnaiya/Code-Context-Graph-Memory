'use client';

export default function ReviewPatterns({ patterns }) {
    if (!patterns || patterns.length === 0) {
        return (
            <div className="card">
                <div className="card-title"><span className="icon">👥</span> TEAM REVIEW PATTERNS</div>
                <div className="empty">
                    <div className="empty-icon">📚</div>
                    <div className="empty-text">Patterns will appear as the team uses the tool</div>
                </div>
            </div>
        );
    }

    return (
        <div className="card">
            <div className="card-title"><span className="icon">👥</span> TEAM REVIEW PATTERNS</div>
            <div className="pattern-list" style={{ gap: '12px' }}>
                {patterns.map((pattern, idx) => (
                    <div
                        key={idx}
                        style={{
                            display: 'flex',
                            alignItems: 'flex-start',
                            gap: '12px',
                            padding: '14px 16px',
                            background: 'rgba(255,255,255,0.02)',
                            borderRadius: 'var(--radius-xs)',
                            border: '1px solid var(--border)',
                        }}
                    >
                        <span style={{ fontSize: '18px' }}>📚</span>
                        <div>
                            <div style={{ fontWeight: 600, fontSize: '14px', marginBottom: '4px' }}>
                                {pattern.name || pattern.properties?.name || 'Pattern'}
                            </div>
                            <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>
                                {pattern.properties?.description || pattern.description || ''}
                            </div>
                            {pattern.properties?.confidence && (
                                <div style={{ fontSize: '11px', color: 'var(--accent-cyan)', marginTop: '4px' }}>
                                    Confidence: {Math.round(pattern.properties.confidence * 100)}%
                                </div>
                            )}
                        </div>
                    </div>
                ))}
            </div>
        </div>
    );
}
