export class ApiError extends Error {
  readonly status: number;
  readonly errorCode: string;
  readonly field: string | undefined;

  readonly retryAfterSeconds: number | undefined;

  constructor(
    status: number,
    errorCode: string,
    message: string,
    field?: string,
    retryAfter?: string | null,
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.errorCode = errorCode;
    this.field = field;
    if (retryAfter && /^\d+$/.test(retryAfter)) {
      const seconds = Number(retryAfter);
      if (Number.isSafeInteger(seconds)) this.retryAfterSeconds = seconds;
    }
  }
}

/** Выполняет типизированный запрос с дедлайном и преобразованием ошибки ответа. */
export async function apiResult<T>(
  request: (signal: AbortSignal) => Promise<{ data?: T; error?: unknown; response: Response }>,
  signal?: AbortSignal,
  timeoutMs = 10_000,
): Promise<T> {
  const controller = new AbortController();
  const cancel = () => {
    controller.abort(signal?.reason);
  };
  signal?.addEventListener("abort", cancel, { once: true });
  if (signal?.aborted) cancel();
  const deadline = setTimeout(() => {
    controller.abort(
      new DOMException("Сервер не ответил вовремя. Попробуй ещё раз.", "TimeoutError"),
    );
  }, timeoutMs);
  try {
    const response = await request(controller.signal);
    if (!response.response.ok) {
      const payload = response.error;
      throw new ApiError(
        response.response.status,
        isErrorPayload(payload) ? payload.error_code : "request_failed",
        isErrorPayload(payload)
          ? payload.message
          : `Ошибка запроса (${String(response.response.status)})`,
        isErrorPayload(payload) && "field" in payload && typeof payload.field === "string"
          ? payload.field
          : undefined,
        response.response.headers.get("Retry-After"),
      );
    }
    if (response.data === undefined) {
      if (response.response.status !== 204) throw new Error("Пустой ответ сервера");
      return undefined as T;
    }
    return response.data;
  } catch (error: unknown) {
    if (controller.signal.aborted) throw controller.signal.reason;
    throw error;
  } finally {
    clearTimeout(deadline);
    signal?.removeEventListener("abort", cancel);
  }
}

function isErrorPayload(payload: unknown): payload is { error_code: string; message: string } {
  return (
    typeof payload === "object" &&
    payload !== null &&
    "error_code" in payload &&
    "message" in payload &&
    typeof payload.error_code === "string" &&
    typeof payload.message === "string"
  );
}
