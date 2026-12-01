import { useQuery } from "@tanstack/react-query";
import { Button, Dialog } from "glisse";
import { getScoring } from "../services/search";
import { ScoreWeights } from "./supplier-display";
/** Объясняет источники и действующие веса рейтинга. */
export function ScoringDialog({
  open,
  onOpenChange,
  accessKey,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  accessKey: string;
}) {
  const scoring = useQuery({
    queryKey: ["scoring", accessKey],
    queryFn: ({ signal }) => getScoring(signal),
    enabled: open && Boolean(accessKey),
    retry: false,
  });
  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title="Как это работает"
      actions={
        <Button
          onClick={() => {
            onOpenChange(false);
          }}
        >
          Закрыть
        </Button>
      }
    >
      <p>
        Поставщики находятся через поиск Яндекса и каталог ProductCenter. Каждое найденное значение
        ведёт на страницу-источник. Юрлицо проверяется по ЕГРЮЛ.
      </p>
      {scoring.isLoading ? <p>Загружаем веса рейтинга…</p> : null}
      {scoring.isError ? <p role="alert">{scoring.error.message}</p> : null}
      {scoring.data ? (
        <table>
          <thead>
            <tr>
              <th>Компонент</th>
              <th>Вес</th>
            </tr>
          </thead>
          <tbody>
            <ScoreWeights weights={scoring.data.weights} />
          </tbody>
        </table>
      ) : null}
    </Dialog>
  );
}
