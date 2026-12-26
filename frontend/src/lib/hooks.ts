import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { errorMessage } from "./api";
import { useI18n } from "./i18n";

/** A write to the Kinly API: refreshes every list on success and shows the server's bilingual error on failure. */
export function useAction<TVars, TData>(
  fn: (vars: TVars) => Promise<TData>,
  opts: { success?: string; onSuccess?: (data: TData) => void } = {},
) {
  const queryClient = useQueryClient();
  const { lang } = useI18n();
  return useMutation({
    mutationFn: fn,
    onSuccess: async (data) => {
      await queryClient.invalidateQueries();
      if (opts.success) toast.success(opts.success);
      opts.onSuccess?.(data);
    },
    onError: (error) => {
      toast.error(errorMessage(error, lang));
    },
  });
}
