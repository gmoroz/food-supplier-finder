import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "./ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogTitle,
  DialogTrigger,
} from "./ui/dialog";
import { Table } from "./ui/table";
import { getScoring } from "../services/search";
import { ScoreWeights } from "./supplier-display";
/** Объясняет источники и действующие веса рейтинга. */
export function ScoringDialog({ accessKey }: { accessKey: string }) {
  const [open, setOpen] = useState(false);
  const scoring = useQuery({
    queryKey: ["scoring", accessKey],
    queryFn: ({ signal }) => getScoring(signal),
    enabled: open && Boolean(accessKey),
    retry: false,
  });
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button variant="ghost">Как это работает</Button>
      </DialogTrigger>
      <DialogContent>
        <DialogTitle>Как это работает</DialogTitle>
        <DialogDescription>
          Поставщики находятся через поиск Яндекса и каталог ProductCenter. Ссылки «Источник» ведут
          на подтверждения найденных сведений. Юрлицо проверяется по ЕГРЮЛ.
        </DialogDescription>
        {scoring.isLoading ? <p>Загружаем веса рейтинга…</p> : null}
        {scoring.isError ? <p role="alert">{scoring.error.message}</p> : null}
        {scoring.data ? (
          <Table>
            <thead>
              <tr>
                <th>Компонент</th>
                <th>Вес</th>
              </tr>
            </thead>
            <tbody>
              <ScoreWeights weights={scoring.data.weights} />
            </tbody>
          </Table>
        ) : null}
        <DialogClose asChild>
          <Button variant="outline" className="justify-self-end">
            Закрыть
          </Button>
        </DialogClose>
      </DialogContent>
    </Dialog>
  );
}
