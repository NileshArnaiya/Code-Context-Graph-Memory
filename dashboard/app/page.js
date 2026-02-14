'use client';

import { useState, useEffect } from 'react';
import TrustScoreOverview from '@/components/TrustScoreOverview';
import HighRiskCodeList from '@/components/HighRiskCodeList';
import AntiPatternsChart from '@/components/AntiPatternsChart';
import AIToolComparison from '@/components/AIToolComparison';
import ActivityFeed from '@/components/ActivityFeed';
import ReviewPatterns from '@/components/ReviewPatterns';

const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://127.0.0.1:7878';

// Demo data for when API is not available
const DEMO_DATA = {
    repository_trust_score: 72,
    graph_stats: { total_nodes: 2341, total_edges: 8932, node_types: { File: 342, Function: 1245, Class: 89, AISession: 47 } },
    high_risk_files: [
        { file: 'src/auth/login.ts', name: 'login.ts', trust_score: 23, ai_tool: 'cursor' },
        { file: 'src/api/payment.js', name: 'payment.js', trust_score: 45, ai_tool: 'copilot' },
        { file: 'src/utils/parser.py', name: 'parser.py', trust_score: 52, ai_tool: 'cursor' },
    ],
    anti_patterns: {
        HARDCODED_SECRET: 8,
        NO_ERROR_HANDLING: 12,
        MISSING_EDGE_CASES: 9,
        INCOMPLETE_CODE: 15,
        GENERIC_NAME: 23,
        SQL_INJECTION: 3,
        SECURITY_VULNERABILITY: 2,
    },
    ai_tool_stats: {
        copilot: { tool: 'copilot', session_count: 34, average_trust: 72 },
        cursor: { tool: 'cursor', session_count: 28, average_trust: 68 },
        antigravity: { tool: 'antigravity', session_count: 15, average_trust: 81 },
    },
    recent_activity: [
        { name: 'cursor-abc12345', properties: { tool: 'cursor', message: 'Added rate limiting', timestamp: new Date(Date.now() - 600000).toISOString() } },
        { name: 'copilot-def67890', properties: { tool: 'copilot', message: 'Refactored auth module', timestamp: new Date(Date.now() - 3600000).toISOString() } },
    ],
    recent_commits: [
        { sha: 'abc12345', short_sha: 'abc12345', message: 'feat: add rate limiting', author: 'dev', timestamp: new Date(Date.now() - 600000).toISOString(), ai_tool: 'cursor', files_changed: 3 },
        { sha: 'def67890', short_sha: 'def67890', message: 'fix: auth redirect', author: 'dev', timestamp: new Date(Date.now() - 7200000).toISOString(), ai_tool: null, files_changed: 1 },
        { sha: 'ghi11223', short_sha: 'ghi11223', message: 'refactor: payment module', author: 'dev', timestamp: new Date(Date.now() - 86400000).toISOString(), ai_tool: 'copilot', files_changed: 5 },
    ],
};

const DEMO_PATTERNS = [
    { name: 'Type annotations', properties: { description: 'Team uses Python type annotations', confidence: 0.8, category: 'typing' } },
    { name: 'Pytest testing', properties: { description: 'Team uses pytest for testing', confidence: 0.9, category: 'testing' } },
    { name: 'Structured logging', properties: { description: 'Team uses logging module instead of print()', confidence: 0.85, category: 'logging' } },
];

export default function Dashboard() {
    const [data, setData] = useState(null);
    const [loading, setLoading] = useState(true);
    const [isDemo, setIsDemo] = useState(false);

    useEffect(() => {
        fetchDashboard();
    }, []);

    async function fetchDashboard() {
        try {
            const res = await fetch(`${API_BASE}/dashboard`, { signal: AbortSignal.timeout(3000) });
            if (!res.ok) throw new Error('API error');
            const json = await res.json();
            setData(json);
            setIsDemo(false);
        } catch {
            // Fall back to demo data
            setData(DEMO_DATA);
            setIsDemo(true);
        } finally {
            setLoading(false);
        }
    }

    if (loading) {
        return (
            <div className="dashboard">
                <div className="loading">
                    <div className="spinner" />
                </div>
            </div>
        );
    }

    const score = data?.repository_trust_score || 0;
    const graphStats = data?.graph_stats || {};
    const nodeTypes = graphStats.node_types || {};

    return (
        <div className="dashboard">
            {/* Header */}
            <header className="dashboard-header">
                <div>
                    <h1>🧠 AI Code Context</h1>
                    <div className="repo-name">Repository Dashboard</div>
                </div>
                <div style={{ display: 'flex', gap: '12px', alignItems: 'center' }}>
                    {isDemo && (
                        <span style={{
                            padding: '6px 14px',
                            borderRadius: '100px',
                            fontSize: '12px',
                            fontWeight: 600,
                            background: 'var(--accent-yellow-dim)',
                            color: 'var(--accent-yellow)',
                            border: '1px solid rgba(255,170,0,0.2)',
                        }}>
                            DEMO MODE
                        </span>
                    )}
                    <div className="status-badge">
                        <span className="status-dot" />
                        {isDemo ? 'API Offline' : 'Monitoring'}
                    </div>
                </div>
            </header>

            {/* Top row — Score + High Risk */}
            <div className="grid-2" style={{ marginBottom: '24px' }}>
                <TrustScoreOverview
                    score={score}
                    stats={{
                        total_nodes: graphStats.total_nodes || 0,
                        total_edges: graphStats.total_edges || 0,
                        total_files: nodeTypes.File || 0,
                    }}
                />
                <HighRiskCodeList files={data?.high_risk_files} />
            </div>

            {/* Middle row — Anti-patterns + Tool comparison */}
            <div className="grid-2" style={{ marginBottom: '24px' }}>
                <AntiPatternsChart patterns={data?.anti_patterns} />
                <AIToolComparison toolStats={data?.ai_tool_stats} />
            </div>

            {/* Bottom row — Activity + Review Patterns */}
            <div className="grid-2">
                <ActivityFeed
                    sessions={data?.recent_activity}
                    commits={data?.recent_commits}
                />
                <ReviewPatterns patterns={isDemo ? DEMO_PATTERNS : []} />
            </div>
        </div>
    );
}
