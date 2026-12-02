import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { inquiryVolumeSchema } from "../lib/schemas";
import { createInquiry, type InquiryRead, type Supplier } from "../services/search";
import { Button } from "./ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogTitle,
  DialogTrigger,
} from "./ui/dialog";
import { Input } from "./ui/input";
import { Textarea } from "./ui/textarea";

function LetterEditor({
  letter,
  setLetter,
  email,
  copied,
  setCopied,
  copyError,
  copyLetter,
}: {
  letter: InquiryRead;
  setLetter: (letter: InquiryRead) => void;
  email: string | undefined;
  copied: boolean;
  setCopied: (copied: boolean) => void;
  copyError: string;
  copyLetter: () => Promise<void>;
}) {
  return (
    <div className="grid min-w-0 gap-4">
      <label className="grid gap-2">
        Тема
        <Input
          value={letter.subject}
          onChange={(event) => {
            setLetter({ ...letter, subject: event.target.value });
            setCopied(false);
          }}
        />
      </label>
      <label className="grid gap-2">
        Текст
        <Textarea
          rows={8}
          value={letter.body}
          onChange={(event) => {
            setLetter({ ...letter, body: event.target.value });
            setCopied(false);
          }}
        />
      </label>
      <div className="flex flex-wrap items-center gap-3">
        <Button
          type="button"
          onClick={() => {
            void copyLetter();
          }}
        >
          Скопировать
        </Button>
        {copied ? <span role="status">Скопировано</span> : null}
        {email ? (
          <a
            className="text-primary underline underline-offset-2"
            href={`mailto:${email}?subject=${encodeURIComponent(letter.subject)}&body=${encodeURIComponent(letter.body)}`}
          >
            Открыть в почте
          </a>
        ) : null}
      </div>
      {copyError ? <p role="alert">{copyError}</p> : null}
    </div>
  );
}

function InquiryForm({
  supplier,
  category,
  region,
  onSuccess,
}: {
  supplier: Supplier;
  category: string | undefined;
  region: string | undefined;
  onSuccess: (letter: InquiryRead) => void;
}) {
  const [volume, setVolume] = useState("");
  const [volumeError, setVolumeError] = useState("");
  const inquiry = useMutation({
    mutationFn: (volume: string) =>
      createInquiry(supplier.domain, {
        ...(category ? { category } : {}),
        ...(region ? { region } : {}),
        ...(volume ? { volume } : {}),
      }),
    onSuccess,
  });
  return (
    <form
      className="grid min-w-0 gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        const parsed = inquiryVolumeSchema.safeParse(volume);
        setVolumeError(parsed.success ? "" : (parsed.error.issues[0]?.message ?? "Неверный объём"));
        if (parsed.success) inquiry.mutate(parsed.data);
      }}
    >
      <label className="grid gap-2">
        Объём закупки
        <Input
          value={volume}
          maxLength={120}
          placeholder="Например, 300 кг в неделю"
          onChange={(event) => {
            setVolume(event.target.value);
            setVolumeError("");
          }}
        />
      </label>
      {volumeError ? <p role="alert">{volumeError}</p> : null}
      {inquiry.isError ? <p role="alert">{inquiry.error.message}</p> : null}
      <Button type="submit" disabled={inquiry.isPending}>
        {inquiry.isPending ? "Составляем письмо…" : "Составить письмо"}
      </Button>
    </form>
  );
}

/** Открывает редактор письма поставщику с параметрами закупки. */
export function InquiryDialog({
  supplier,
  category,
  region,
}: {
  supplier: Supplier;
  category?: string | undefined;
  region?: string | undefined;
}) {
  const [letter, setLetter] = useState<InquiryRead | null>(null);
  const [copied, setCopied] = useState(false);
  const [copyError, setCopyError] = useState("");
  async function copyLetter() {
    if (!letter) return;
    try {
      await navigator.clipboard.writeText(`${letter.subject}\n\n${letter.body}`);
      setCopied(true);
      setCopyError("");
    } catch {
      setCopyError("Не удалось скопировать письмо. Скопируйте текст вручную.");
    }
  }
  return (
    <Dialog>
      <DialogTrigger asChild>
        <Button type="button" variant="outline">
          Запросить КП
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogTitle>Запросить КП</DialogTitle>
        <DialogDescription>
          Составьте письмо поставщику «{supplier.name}» и отредактируйте его перед отправкой.
        </DialogDescription>
        <InquiryForm
          supplier={supplier}
          category={category}
          region={region}
          onSuccess={(letter) => {
            setLetter(letter);
            setCopied(false);
          }}
        />
        {letter ? (
          <LetterEditor
            letter={letter}
            setLetter={setLetter}
            email={supplier.emails[0]}
            copied={copied}
            setCopied={setCopied}
            copyError={copyError}
            copyLetter={copyLetter}
          />
        ) : null}
        <DialogClose asChild>
          <Button type="button" variant="outline" className="justify-self-end">
            Закрыть
          </Button>
        </DialogClose>
      </DialogContent>
    </Dialog>
  );
}
