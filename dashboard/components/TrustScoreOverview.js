'use client';

export default function TrustScoreOverview({ score, trend, stats }) {
    const grade = score >= 90 ? 'A' : score >= 80 ? 'B' : score >= 70 ? 'C' : score >= 60 ? 'D' : 'F';
    const level = score >= 70 ? 'high' : score >= 50 ? 'medium' : 'low';

    return (
        <div className="card trust-hero">
            <div className="card-title"><span className="icon">📊</span> TRUST SCORE</div>
            <div className={`trust-score-value ${level}`}>{score}</div>
            <div className="trust-score-label">out of 100 — Grade {grade}</div>
            <div className="trust-bar">
                <div
                    className={`trust-bar-fill ${level}`}
                    style={{ width: `${score}%` }}
                />
            </div>
            {trend !== undefined && (
                <div className="trust-trend" style={{ color: trend >= 0 ? 'var(--accent-green)' : 'var(--accent-red)' }}>
                    {trend >= 0 ? '↑' : '↓'} {Math.abs(trend)} points
                </div>
            )}
            {stats && (
                <div className="stats-row">
                    <div className="stat-item">
                        <div className="stat-value" style={{ color: 'var(--accent-cyan)' }}>{stats.total_nodes || 0}</div>
                        <div className="stat-label">Nodes</div>
                    </div>
                    <div className="stat-item">
                        <div className="stat-value" style={{ color: 'var(--accent-purple)' }}>{stats.total_edges || 0}</div>
                        <div className="stat-label">Edges</div>
                    </div>
                    <div className="stat-item">
                        <div className="stat-value" style={{ color: 'var(--accent-green)' }}>{stats.total_files || 0}</div>
                        <div className="stat-label">Files</div>
                    </div>
                </div>
            )}
        </div>
    );
}
