import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

/** Хранит состояние ключа и сбрасывает его после отказа API. */
export function useAccess() {
  const [key, setKey] = useState(() => localStorage.getItem("access-key") ?? "");
  const cache = useQueryClient();
  useEffect(() => {
    const deny = () => {
      localStorage.removeItem("access-key");
      setKey("");
      cache.clear();
    };
    window.addEventListener("access-denied", deny);
    return () => {
      window.removeEventListener("access-denied", deny);
    };
  }, [cache]);
  function logout() {
    localStorage.removeItem("access-key");
    setKey("");
    cache.clear();
  }
  return { key, setKey, logout };
}
