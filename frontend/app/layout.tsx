import type { Metadata } from 'next'
import './globals.css'
import { TopNav } from '@/components/TopNav'

export const metadata: Metadata = {
  title: 'ATL — AI Tech Lead',
  description: 'Check Point VPN Diagnostic Copilot for TAC Engineers',
}

export default function RootLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return (
    <html lang="en" className="dark">
      <body>
        <TopNav />
        <div className="pt-14">{children}</div>
      </body>
    </html>
  )
}
