/** Имитирует зависший HTTP-ответ до отмены переданным сигналом. */
export function pendingResponse(signal: AbortSignal | null | undefined): Promise<never> {
  return new Promise((_resolve, reject) => {
    signal?.addEventListener(
      "abort",
      () => {
        reject(new DOMException("Request aborted", "AbortError"));
      },
      { once: true },
    );
  });
}
