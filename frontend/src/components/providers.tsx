"use client";

import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { ApiError } from "@/lib/api";
import { I18nProvider } from "@/lib/i18n";
import { ThemeProvider } from "@/lib/theme";

/** True when the server's answer shows that the account we think is signed in is out of date. */
function accountChanged(err: unknown) {
  return err instanceof ApiError && (err.status === 401 || err.code === "email_not_verified");
}

function createQueryClient() {
  // All tabs of a browser share one login. When another tab changed the account, ask again who is signed in; the app
  // shell then opens the right page instead of leaving an error under a form that can never be sent.
  const onError = (err: unknown) => {
    if (accountChanged(err)) client.invalidateQueries({ queryKey: ["session"] });
  };
  const client = new QueryClient({
    queryCache: new QueryCache({ onError }),
    mutationCache: new MutationCache({ onError }),
    defaultOptions: {
      queries: {
        staleTime: 15_000,
        refetchOnWindowFocus: false,
        retry: (count, err) => !(err instanceof ApiError && err.status < 500) && count < 2,
      },
    },
  });
  return client;
}

export function Providers({ children }: { children: React.ReactNode }) {
  const [client] = useState(createQueryClient);
  return (
    <QueryClientProvider client={client}>
      <ThemeProvider>
        <I18nProvider>{children}</I18nProvider>
      </ThemeProvider>
    </QueryClientProvider>
  );
}
