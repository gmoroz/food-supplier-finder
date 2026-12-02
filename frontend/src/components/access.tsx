import { useMutation } from "@tanstack/react-query";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "./ui/dialog";
import { useState } from "react";
import type { useAccess } from "./use-access";
import { ApiError } from "../services/http";
import { checkAccess } from "../services/search";

/** Запрашивает и проверяет ключ доступа в модальном окне. */
export function AccessModal({ access }: { access: ReturnType<typeof useAccess> }) {
  const [candidate, setCandidate] = useState("");
  const mutation = useMutation({
    mutationFn: checkAccess,
    onSuccess: (_, verifiedKey) => {
      localStorage.setItem("access-key", verifiedKey);
      access.setKey(verifiedKey);
      setCandidate("");
    },
  });
  return (
    <Dialog open={!access.key}>
      <DialogContent
        onEscapeKeyDown={(event) => {
          event.preventDefault();
        }}
        onInteractOutside={(event) => {
          event.preventDefault();
        }}
      >
        <DialogTitle>Введите ключ доступа</DialogTitle>
        <DialogDescription>Используйте ключ из приглашения.</DialogDescription>
        <form
          className="grid gap-4"
          onSubmit={(event) => {
            event.preventDefault();
            mutation.mutate(candidate);
          }}
        >
          <label className="grid gap-2">
            Ключ доступа
            <Input
              type="password"
              value={candidate}
              onChange={(event) => {
                setCandidate(event.target.value);
              }}
              autoComplete="off"
            />
          </label>
          {mutation.isError ? (
            <p role="alert">
              {mutation.error instanceof ApiError && mutation.error.status === 401
                ? "Ключ не подошёл"
                : "Не удалось проверить ключ. Попробуйте ещё раз."}
            </p>
          ) : null}
          <Button type="submit" disabled={!candidate || mutation.isPending}>
            {mutation.isPending ? "Проверяем ключ…" : "Войти"}
          </Button>
        </form>
      </DialogContent>
    </Dialog>
  );
}
