import React, { createContext, useContext, useState } from 'react';

const LayoutContext = createContext({
  sidebarCollapsed: false,
  setSidebarCollapsed: () => {},
  toggleSidebarCollapsed: () => {},
  mobileDrawerOpen: false,
  setMobileDrawerOpen: () => {},
  toggleMobileDrawer: () => {},
  closeMobileDrawer: () => {}
});

export function LayoutProvider({ children }) {
  const [sidebarCollapsed, setSidebarCollapsed] = useState(() => {
    try {
      return localStorage.getItem('operix_sidebar_collapsed') === 'true';
    } catch {
      return false;
    }
  });
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);

  const toggleSidebarCollapsed = () => {
    setSidebarCollapsed((prev) => {
      const next = !prev;
      try {
        localStorage.setItem('operix_sidebar_collapsed', String(next));
      } catch {}
      return next;
    });
  };

  const toggleMobileDrawer = () => setMobileDrawerOpen((prev) => !prev);
  const closeMobileDrawer = () => setMobileDrawerOpen(false);

  return (
    <LayoutContext.Provider
      value={{
        sidebarCollapsed,
        setSidebarCollapsed,
        toggleSidebarCollapsed,
        mobileDrawerOpen,
        setMobileDrawerOpen,
        toggleMobileDrawer,
        closeMobileDrawer
      }}
    >
      {children}
    </LayoutContext.Provider>
  );
}

export function useLayout() {
  return useContext(LayoutContext);
}
