"use client";

import { useRef, useState } from "react";
import { UploadCloud } from "lucide-react";
import { cn } from "@/lib/utils";

export const ACCEPTED_EXTENSIONS = [".pdf", ".docx", ".png", ".jpg", ".jpeg"];
export const ACCEPT_ATTR = ACCEPTED_EXTENSIONS.join(",");

export function isAcceptedFile(file: File) {
  const name = file.name.toLowerCase();
  return ACCEPTED_EXTENSIONS.some((ext) => name.endsWith(ext));
}

export function Dropzone({
  onFiles,
  disabled,
  busy,
  className,
}: {
  onFiles: (files: File[]) => void;
  disabled?: boolean;
  busy?: boolean;
  className?: string;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);

  const handle = (list: FileList | null) => {
    if (!list || list.length === 0) return;
    onFiles(Array.from(list));
    if (input.current) input.current.value = "";
  };

  return (
    <div
      role="button"
      tabIndex={0}
      onClick={() => !disabled && input.current?.click()}
      onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && !disabled && input.current?.click()}
      onDragOver={(e) => {
        e.preventDefault();
        if (!disabled) setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setOver(false);
        if (!disabled) handle(e.dataTransfer.files);
      }}
      className={cn(
        "group relative flex cursor-pointer flex-col items-center justify-center overflow-hidden rounded-xl border-2 border-dashed px-6 py-10 text-center transition-all",
        over ? "glow-primary border-primary bg-primary/10" : "border-border bg-card/40 hover:border-primary/50 hover:bg-card/70",
        (disabled || busy) && "pointer-events-none opacity-60",
        className
      )}
    >
      <input
        ref={input}
        type="file"
        multiple
        accept={ACCEPT_ATTR}
        className="hidden"
        onChange={(e) => handle(e.target.files)}
      />
      {busy && <div className="shimmer absolute inset-x-0 top-0 h-0.5" />}
      <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-full border bg-muted/50 transition-colors group-hover:border-primary/50">
        <UploadCloud className="h-5 w-5 text-primary" />
      </div>
      <div className="text-sm font-medium">{busy ? "Uploading and analyzing…" : "Drop files here or click to browse"}</div>
      <div className="mt-1 text-xs text-muted-foreground">
        Policies, procedures and evidence — <span className="font-mono">PDF · DOCX · PNG · JPEG</span> (max 50 MB each)
      </div>
    </div>
  );
}
