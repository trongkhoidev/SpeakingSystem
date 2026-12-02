import React from 'react';
import { Outlet } from 'react-router-dom';
import { Navbar } from './Navbar';
import { AppSidebar } from './AppSidebar';
import { MobileBottomNav } from './MobileBottomNav';

interface AppLayoutProps {
  children?: React.ReactNode;
}

export function AppLayout({ children }: AppLayoutProps) {
  const [isSidebarCollapsed, setIsSidebarCollapsed] = React.useState(() => {
    try { return localStorage.getItem('sidebar-collapsed') === '1'; } catch { return false; }
  });
  const toggleSidebar = () => setIsSidebarCollapsed(collapsed => {
    try { localStorage.setItem('sidebar-collapsed', collapsed ? '0' : '1'); } catch { /* storage blocked: keep in-memory state */ }
    return !collapsed;
  });

  return (
    <div className={isSidebarCollapsed ? "app-root sidebar-collapsed" : "app-root"}>
      {/* ── 1. Navbar ngang trên cùng (60px) ── */}
      <Navbar onToggleSidebar={toggleSidebar} />

      {/* ── 2. Body: Sidebar (240px) + Main (flex:1) ── */}
      <div className="app-body">
        <AppSidebar isCollapsed={isSidebarCollapsed} onToggle={toggleSidebar} />
        <main className="app-main">
          <div className="page-enter">
            {children || <Outlet />}
          </div>
        </main>
      </div>

      {/* ── 3. Mobile bottom nav (chỉ hiện < 768px) ── */}
      <MobileBottomNav />
    </div>
  );
}
