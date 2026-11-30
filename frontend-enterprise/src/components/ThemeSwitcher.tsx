import { cn } from '@/lib/utils';
import { applyTheme, THEMES, useTheme } from '../lib/theme';

export function ThemeSwitcher({ className }: { className?: string }) {
  const theme = useTheme();

  return (
    <div className={cn('flex items-center gap-[4px]', className)} role="group" aria-label="界面主题">
      {THEMES.map((item) => (
        <button
          key={item.key}
          type="button"
          aria-label={item.label}
          aria-pressed={theme === item.key}
          title={`${item.label} · ${item.hint}`}
          onClick={() => applyTheme(item.key)}
          className={cn(
            'flex items-center gap-[5px] rounded-[3px] border px-[7px] py-[3px] text-[10.5px] transition-colors',
            theme === item.key
              ? 'border-[var(--accent)] text-foreground'
              : 'border-transparent text-muted-foreground hover:border-border',
          )}
        >
          <span
            className="size-[9px] rounded-[1px] border"
            style={{ background: item.swatch, borderColor: item.ring }}
          />
          {item.label}
        </button>
      ))}
    </div>
  );
}
