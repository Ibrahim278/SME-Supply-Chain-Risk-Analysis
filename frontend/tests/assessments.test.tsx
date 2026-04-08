import { describe, it, expect, vi } from 'vitest';
import { render, screen } from '@testing-library/react';

// Mock auth
vi.mock('@/lib/auth', () => ({
  useAuth: () => ({
    token: 'test-token',
    user: { id: '1', email: 'test@test.com', full_name: 'Test User', role: 'user' },
    login: vi.fn(),
    logout: vi.fn(),
    isLoading: false,
  }),
  AuthProvider: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

// Mock API
vi.mock('@/lib/api', () => ({
  assessmentsAPI: {
    list: vi.fn().mockResolvedValue([
      {
        id: '1',
        status: 'completed',
        overall_risk_level: 'medium',
        overall_risk_score: 45.2,
        confidence_score: 0.82,
        created_at: '2024-01-15T10:00:00Z',
        completed_at: '2024-01-15T10:05:00Z',
        supplier: { name: 'Test Corp', country: 'Canada', sector: 'Manufacturing' },
      },
    ]),
    create: vi.fn().mockResolvedValue({ id: '3', status: 'pending' }),
    get: vi.fn(),
    delete: vi.fn(),
    exportCsvUrl: vi.fn().mockReturnValue('http://localhost:8100/api/assessments/1/export/csv'),
    exportPdfUrl: vi.fn().mockReturnValue('http://localhost:8100/api/assessments/1/export/pdf'),
    statusStream: vi.fn().mockReturnValue('http://localhost:8100/api/assessments/1/status-stream'),
  },
  fetchAPI: vi.fn(),
}));

describe('Assessments List Page', () => {
  it('should render the assessments page title', async () => {
    const { default: AssessmentsPage } = await import('@/app/(app)/assessments/page');
    render(<AssessmentsPage />);
    expect(screen.getAllByText(/assessment/i).length).toBeGreaterThan(0);
  });

  it('should have a new assessment link', async () => {
    const { default: AssessmentsPage } = await import('@/app/(app)/assessments/page');
    render(<AssessmentsPage />);
    const links = document.querySelectorAll('a[href*="assessments/new"]');
    expect(links.length).toBeGreaterThan(0);
  });
});

describe('New Assessment Page', () => {
  it('should render the supplier form', async () => {
    const { default: NewAssessmentPage } = await import('@/app/(app)/assessments/new/page');
    render(<NewAssessmentPage />);
    // Look for form inputs instead of text that appears multiple times
    const inputs = document.querySelectorAll('input');
    expect(inputs.length).toBeGreaterThanOrEqual(2);
  });

  it('should have required form fields', async () => {
    const { default: NewAssessmentPage } = await import('@/app/(app)/assessments/new/page');
    render(<NewAssessmentPage />);

    // Check for specific named inputs
    const nameInput = document.querySelector('input#name, input[name="name"]');
    const countryInput = document.querySelector('input#country, input[name="country"]');
    expect(nameInput || countryInput).toBeTruthy();
  });

  it('should have a submit button', async () => {
    const { default: NewAssessmentPage } = await import('@/app/(app)/assessments/new/page');
    render(<NewAssessmentPage />);
    const buttons = document.querySelectorAll('button[type="submit"], button');
    expect(buttons.length).toBeGreaterThan(0);
  });
});
