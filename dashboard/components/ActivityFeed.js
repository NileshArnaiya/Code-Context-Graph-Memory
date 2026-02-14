'use client';

export default function ActivityFeed({ sessions, commits }) {
    const items = [];

    // Merge sessions and commits into a single timeline
    if (sessions) {
        sessions.forEach((s) => {
            const tool = s.properties?.tool || s.name?.split('-')[0] || 'AI';
            items.push({
                type: 'session',
                icon: '🤖',
                text: `<strong>${tool}</strong> session: ${s.properties?.message || s.name || 'Code changes'}`,
                time: s.properties?.timestamp || s.created_at,
                score: s.properties?.trust_score,
            });
        });
    }

    if (commits) {
        commits.forEach((c) => {
            const emoji = c.ai_tool ? '🤖' : '👤';
            items.push({
                type: 'commit',
                icon: emoji,
                text: `<strong>${c.short_sha || c.sha?.slice(0, 8)}</strong> ${c.message?.slice(0, 60)}${c.ai_tool ? ` (${c.ai_tool})` : ''}`,
                time: c.timestamp,
            });
        });
    }

    // Sort by time descending
    items.sort((a, b) => (b.time || '').localeCompare(a.time || ''));

    if (items.length === 0) {
        return (
            <div className="card">
                <div className="card-title"><span className="icon">📈</span> RECENT ACTIVITY</div>
                <div className="empty">
                    <div className="empty-icon">📭</div>
                    <div className="empty-text">No activity yet</div>
                </div>
            </div>
        );
    }

    return (
        <div className="card">
            <div className="card-title"><span className="icon">📈</span> RECENT ACTIVITY</div>
            <div className="activity-list">
                {items.slice(0, 12).map((item, idx) => (
                    <div className="activity-item" key={idx}>
                        <div className="activity-icon">{item.icon}</div>
                        <div className="activity-text" dangerouslySetInnerHTML={{ __html: item.text }} />
                        <div className="activity-time">{formatTime(item.time)}</div>
                    </div>
                ))}
            </div>
        </div>
    );
}

function formatTime(isoString) {
    if (!isoString) return '';
    try {
        const d = new Date(isoString);
        const now = new Date();
        const diff = (now - d) / 1000;

        if (diff < 60) return 'just now';
        if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
        if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
        if (diff < 604800) return `${Math.floor(diff / 86400)}d ago`;
        return d.toLocaleDateString();
    } catch {
        return '';
    }
}
