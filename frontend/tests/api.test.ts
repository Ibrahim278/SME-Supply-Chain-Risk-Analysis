import { describe, it, expect, vi, beforeEach } from 'vitest';

// We test the API client by mocking global fetch and importing the module
const mockFetch = vi.fn();
global.fetch = mockFetch;

describe('API Client', () => {
  beforeEach(() => {
    mockFetch.mockReset();
  });

  describe('authAPI', () => {
    it('should call login endpoint with correct params', async () => {
      mockFetch.mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => ({ access_token: 'jwt-token', refresh_token: 'ref-token', token_type: 'bearer' }),
      });

      const { authAPI } = await import('@/lib/api');
      const result = await authAPI.login('user@test.com', 'password123');

      expect(result.access_token).toBe('jwt-token');
      expect(result.token_type).toBe('bearer');
      expect(mockFetch).toHaveBeenCalledWith(
        expect.stringContaining('/api/auth/login'),
        expect.objectContaining({ method: 'POST' }),
      );
    });

    it('should call register endpoint', async () => {
      mockFetch.mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => ({ id: '1', email: 'new@test.com', full_name: 'New', role: 'user' }),
      });

      const { authAPI } = await import('@/lib/api');
      const result = await authAPI.register('new@test.com', 'password123', 'New');
      expect(result.email).toBe('new@test.com');
    });

    it('should throw on failed auth', async () => {
      mockFetch.mockResolvedValueOnce({
        ok: false,
        status: 401,
        json: async () => ({ detail: 'Invalid credentials' }),
      });

      const { authAPI } = await import('@/lib/api');
      await expect(authAPI.login('bad@test.com', 'wrong'))
        .rejects.toThrow('Invalid credentials');
    });
  });

  describe('assessmentsAPI', () => {
    it('should list assessments with auth token', async () => {
      mockFetch.mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => [{ id: '1', status: 'completed' }, { id: '2', status: 'pending' }],
      });

      const { assessmentsAPI } = await import('@/lib/api');
      const result = await assessmentsAPI.list('test-token');

      expect(result).toHaveLength(2);
      expect(mockFetch).toHaveBeenCalledWith(
        expect.stringContaining('/api/assessments'),
        expect.objectContaining({
          headers: expect.objectContaining({
            'Authorization': 'Bearer test-token',
          }),
        }),
      );
    });

    it('should create assessment', async () => {
      mockFetch.mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => ({ id: '3', status: 'pending' }),
      });

      const { assessmentsAPI } = await import('@/lib/api');
      const result = await assessmentsAPI.create('token', {
        supplier: { name: 'Test', country: 'CA', sector: 'Tech' },
      });
      expect(result.status).toBe('pending');
    });

    it('should get assessment by ID', async () => {
      mockFetch.mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => ({ id: 'abc-123', status: 'completed', overall_risk_level: 'medium' }),
      });

      const { assessmentsAPI } = await import('@/lib/api');
      const result = await assessmentsAPI.get('token', 'abc-123');
      expect(result.id).toBe('abc-123');
      expect(result.overall_risk_level).toBe('medium');
    });

    it('should delete assessment', async () => {
      mockFetch.mockResolvedValueOnce({
        ok: true,
        status: 204,
      });

      const { assessmentsAPI } = await import('@/lib/api');
      await assessmentsAPI.delete('token', 'abc-123');
      expect(mockFetch).toHaveBeenCalledWith(
        expect.stringContaining('/api/assessments/abc-123'),
        expect.objectContaining({ method: 'DELETE' }),
      );
    });

    it('should generate correct export URLs', async () => {
      const { assessmentsAPI } = await import('@/lib/api');

      const csvUrl = assessmentsAPI.exportCsvUrl('abc-123');
      expect(csvUrl).toContain('/api/assessments/abc-123/export/csv');

      const pdfUrl = assessmentsAPI.exportPdfUrl('abc-123');
      expect(pdfUrl).toContain('/api/assessments/abc-123/export/pdf');
    });

    it('should generate status stream URL', async () => {
      const { assessmentsAPI } = await import('@/lib/api');
      const url = assessmentsAPI.statusStream('abc-123');
      expect(url).toContain('/api/assessments/abc-123/status-stream');
    });
  });

  describe('Admin APIs', () => {
    it('should list SRMF themes', async () => {
      mockFetch.mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => [{ theme_id: 'sanctions', name: 'Sanctions' }],
      });

      const { srmfAPI } = await import('@/lib/api');
      const result = await srmfAPI.themes('admin-token');
      expect(result).toHaveLength(1);
    });

    it('should list SRMF sources', async () => {
      mockFetch.mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => [{ source_id: 'opensanctions', label: 'OpenSanctions' }],
      });

      const { srmfAPI } = await import('@/lib/api');
      const result = await srmfAPI.sources('admin-token');
      expect(result).toHaveLength(1);
    });

    it('should fetch source catalog overview', async () => {
      mockFetch.mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => ({ trust_tiers: [], sources: [], domain_trust: [], playbooks: [] }),
      });

      const { srmfAPI } = await import('@/lib/api');
      const result = await srmfAPI.sourceCatalog('admin-token');
      expect(result.trust_tiers).toHaveLength(0);
      expect(result.sources).toHaveLength(0);
    });

    it('should list countries', async () => {
      mockFetch.mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => [{ id: '1', name: 'Canada', code: 'CA' }],
      });

      const { countriesAPI } = await import('@/lib/api');
      const result = await countriesAPI.list('admin-token');
      expect(result).toHaveLength(1);
    });
  });
});
