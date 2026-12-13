import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Toaster } from "sonner";
import { Layout } from "./Layout";
import { DashboardPage } from "../features/dashboard/DashboardPage";
import { InboxPage } from "../features/invoices/InboxPage";
import { ReviewPage } from "../features/review/ReviewPage";
import { SearchPage } from "../features/search/SearchPage";
import { CrossVerifyPage } from "../features/verify/CrossVerifyPage";
import { ActivityPage } from "../features/activity/ActivityPage";
import { SettingsPage } from "../features/settings/SettingsPage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 10_000, retry: 1, refetchOnWindowFocus: false },
  },
});

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route element={<Layout />}>
            <Route path="/" element={<DashboardPage />} />
            <Route path="/invoices" element={<InboxPage />} />
            <Route path="/invoices/:id" element={<ReviewPage />} />
            <Route path="/search" element={<SearchPage />} />
            <Route path="/cross-verify" element={<CrossVerifyPage />} />
            <Route path="/activity" element={<ActivityPage />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
      <Toaster position="bottom-right" richColors closeButton />
    </QueryClientProvider>
  );
}
