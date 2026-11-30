import { describe, expect, it } from 'vitest';

import { courtMinistrySlug } from './CourtPage';

describe('courtMinistrySlug', () => {
  it('uses the shared ministry rules for employee classification', () => {
    expect(courtMinistrySlug({ name: '单证员' })).toBe('bing');
    expect(courtMinistrySlug({ name: '财务专员' })).toBe('hu');
    expect(courtMinistrySlug({ name: 'IT 工程师' })).toBe('gong');
  });

  it('keeps unmatched employees under the premier office', () => {
    expect(courtMinistrySlug({ name: '跨部门协调员' })).toBe('shangshu');
  });
});
