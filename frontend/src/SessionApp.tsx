import { useSyncExternalStore } from 'react';
import { QueryClientProvider } from '@tanstack/react-query';
import { ReactQueryDevtools } from '@tanstack/react-query-devtools';
import { RouterProvider } from 'react-router/dom';
import { getQueryClientVersion, queryClient } from '@/lib/queryClient';
import { subscribeSession } from '@/lib/session';
import { router } from '@/router';

export function SessionApp() {
  const version = useSyncExternalStore(subscribeSession, getQueryClientVersion);
  return (
    <QueryClientProvider key={version} client={queryClient}>
      <RouterProvider router={router} />
      {import.meta.env.DEV && <ReactQueryDevtools />}
    </QueryClientProvider>
  );
}
