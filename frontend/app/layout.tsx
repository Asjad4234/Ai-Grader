import type { Metadata } from 'next'
import './globals.css'

export const metadata: Metadata = {
  title: 'AI Grader - Student Grades',
  description: 'View and manage student assignment grades',
}

export default function RootLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  )
}

