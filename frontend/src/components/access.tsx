import { useMutation } from "@tanstack/react-query";
import { Button, Input, Modal } from "glisse";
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
    <Modal open={!access.key} title="Введите ключ доступа" dismissible={false} closeButton={false}>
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
            onValueChange={setCandidate}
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
        <Button type="submit" variant="filled" loading={mutation.isPending} disabled={!candidate}>
          Войти
        </Button>
      </form>
    </Modal>
  );
}
