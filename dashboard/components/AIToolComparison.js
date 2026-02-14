'use client';

const TOOL_COLORS = {
    cursor: '#ff6b6b',
    copilot: '#4ecdc4',
    antigravity: '#9966ff',
    claude: '#ff9f43',
    vscode: '#007acc',
    unknown: '#636e72',
};

const TOOL_NAMES = {
    cursor: 'Cursor AI',
    copilot: 'GitHub Copilot',
    antigravity: 'Antigravity',
    claude: 'Claude (API)',
    vscode: 'VS Code',
};

export default function AIToolComparison({ toolStats }) {
    if (!toolStats || Object.keys(toolStats).length === 0) {
        return (
            <div className="card">
                <div className="card-title"><span className="icon">🤖</span> AI TOOL COMPARISON</div>
                <div className="empty">
                    <div className="empty-icon">🔍</div>
                    <div className="empty-text">No AI tool data yet</div>
                </div>
            </div>
        );
    }

    const tools = Object.values(toolStats).sort(
        (a, b) => (b.average_trust || 0) - (a.average_trust || 0)
    );

    return (
        <div className="card">
            <div className="card-title"><span className="icon">🤖</span> AI TOOL COMPARISON</div>
            <div className="tool-list">
                {tools.map((tool) => {
                    const score = tool.average_trust || 0;
                    const level = score >= 70 ? 'high' : score >= 50 ? 'medium' : 'low';
                    const color = TOOL_COLORS[tool.tool] || TOOL_COLORS.unknown;

                    return (
                        <div className="tool-item" key={tool.tool}>
                            <div className="tool-header">
                                <div className="tool-name">{TOOL_NAMES[tool.tool] || tool.tool}</div>
                                <div className="tool-score" style={{ color }}>
                                    {score}/100
                                </div>
                            </div>
                            <div className="tool-bar-track">
                                <div
                                    className="tool-bar-fill"
                                    style={{
                                        width: `${score}%`,
                                        background: `linear-gradient(90deg, ${color}, ${color}88)`,
                                    }}
                                />
                            </div>
                            <div className="tool-meta">
                                <span>{tool.session_count} sessions</span>
                            </div>
                        </div>
                    );
                })}
            </div>
        </div>
    );
}
