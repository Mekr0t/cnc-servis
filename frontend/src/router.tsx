import {
  BarChart3, BookOpen, ClipboardList, LayoutGrid, SlidersHorizontal, Wrench,
} from 'lucide-react';
import { createBrowserRouter } from 'react-router-dom';
import { FleetOverview } from './components/fleet-overview';
import { AppLayout, Screen } from './components/screens';
import { RequireAdmin, SessionBoundary, SessionLayout } from './components/session-layout';

const lazyDestinations = [
  { path: '/recommendations', title: 'Recommendations', icon: ClipboardList,
    lazy: async () => ({ Component: (await import('./components/recommendations-page')).RecommendationsPage }) },
  { path: '/work-orders', title: 'Work orders', icon: Wrench,
    lazy: async () => ({ Component: (await import('./components/work-orders-page')).WorkOrdersPage }) },
  { path: '/what-if', title: 'What-if simulator', icon: SlidersHorizontal,
    lazy: async () => ({ Component: (await import('./components/what-if-page')).WhatIfPage }) },
  { path: '/models', title: 'Models & data', icon: BarChart3,
    lazy: async () => ({ Component: (await import('./components/models-page')).ModelsPage }) },
];

const destinations = [
  { path: '/actions', title: 'Action catalog', icon: BookOpen, description: 'Available maintenance actions will appear here.' },
];

const sections = [{ path: '/', title: 'Fleet overview', icon: LayoutGrid }, ...lazyDestinations, ...destinations];

const operationalRoutes = [
  {
    element: <SessionLayout sections={sections} />,
    children: [
      { index: true, element: <FleetOverview /> },
      {
        element: <RequireAdmin />,
        children: [{
          path: '/accounts',
          lazy: async () => ({ Component: (await import('./components/accounts-page')).AccountsPage }),
          hydrateFallbackElement: <p role="status">Loading accounts…</p>,
        }],
      },
      ...lazyDestinations.map(({ path, title, lazy }) => ({
        path, lazy, hydrateFallbackElement: <p className="empty" role="status">Loading {title.toLowerCase()}…</p>,
      })),
      ...destinations.map(({ path, title, description }) => ({
        path,
        element: <Screen title={title} description={description} />,
      })),
      {
        path: '/machines/:id',
        lazy: async () => ({ Component: (await import('./components/machine-detail')).MachineDetail }),
        hydrateFallbackElement: <p className="empty" role="status">Loading machine…</p>,
      },
      {
        path: '*',
        element: <Screen title="Page not found" description="Check the address or return to the fleet overview." backToFleet />,
      },
    ],
  },
];

export const router = createBrowserRouter([{
  element: <SessionBoundary />,
  children: [
    {
      element: <AppLayout sections={[]} showAssistant={false} />,
      children: [{
        path: '/login',
        lazy: async () => ({ Component: (await import('./components/login-page')).LoginPage }),
        hydrateFallbackElement: <p role="status">Loading sign-in…</p>,
      }],
    },
    ...operationalRoutes,
  ],
}]);
