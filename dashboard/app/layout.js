import './globals.css';

export const metadata = {
    title: 'AI Code Context — Dashboard',
    description: 'AI code quality dashboard: trust scores, anti-pattern detection, and AI tool analytics',
};

export default function RootLayout({ children }) {
    return (
        <html lang="en">
            <body>{children}</body>
        </html>
    );
}
