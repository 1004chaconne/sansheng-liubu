// @vitest-environment jsdom

import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';

import { ThemeSwitcher } from './ThemeSwitcher';

afterEach(() => {
  cleanup();
  document.documentElement.removeAttribute('data-theme');
  localStorage.clear();
});

describe('ThemeSwitcher', () => {
  it('applies and persists the selected theme', () => {
    render(<ThemeSwitcher />);

    fireEvent.click(screen.getByRole('button', { name: '青白' }));

    expect(document.documentElement.getAttribute('data-theme')).toBe('azure');
    expect(localStorage.getItem('sansheng_theme')).toBe('azure');
    expect(screen.getByRole('button', { name: '青白' }).getAttribute('aria-pressed')).toBe('true');
  });
});
