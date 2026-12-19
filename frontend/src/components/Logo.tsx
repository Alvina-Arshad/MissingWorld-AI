export function LogoMark({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden className="shrink-0">
      <rect width="32" height="32" rx="7" fill="var(--c-brand)" />
      <path d="M16 6.5a9.5 9.5 0 0 0 0 19z" fill="#FFFFFF" />
      <path d="M16 6.5a9.5 9.5 0 0 1 0 19" fill="none" stroke="#FFFFFF" strokeWidth="1.8" strokeDasharray="2.2 2.2" strokeLinecap="round" />
      <circle cx="20.2" cy="12.6" r="1.3" fill="#A3CABC" />
      <circle cx="21.6" cy="17" r="1.3" fill="#D7A5A0" />
      <circle cx="19.4" cy="21" r="1.3" fill="#A3CABC" />
    </svg>
  );
}

export function Logo({ collapsed = false }: { collapsed?: boolean }) {
  return (
    <div className="flex items-center gap-2.5 min-w-0">
      <LogoMark />
      {!collapsed && (
        <div className="min-w-0 leading-tight">
          <div className="font-semibold text-[0.9375rem] text-ink truncate">MissingWorld <span className="text-brand">AI</span></div>
          <div className="text-[0.6875rem] text-muted truncate">Evidence Intelligence</div>
        </div>
      )}
    </div>
  );
}
