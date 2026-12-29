import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { FirstLoginWelcome } from '../src/pages/customer/FirstLoginWelcome';

const mocks = vi.hoisted(() => ({ auth: null as unknown, post: vi.fn() }));

vi.mock('../src/context/AuthContext', () => ({ useAuth: () => mocks.auth }));
vi.mock('../src/services/api', () => ({ default: { post: mocks.post } }));

describe('first login welcome', () => {
  beforeEach(() => vi.clearAllMocks());

  it('shows the workflow and persists completion before closing', async () => {
    const refreshUser = vi.fn().mockResolvedValue(undefined);
    mocks.auth = { user: { full_name: 'A. Customer', role: 'CUSTOMER', welcome_completed: false }, refreshUser };
    mocks.post.mockResolvedValue({ data: {} });
    render(<FirstLoginWelcome />);
    expect(screen.getByRole('dialog', { name: /welcome, a\. customer/i })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /continue to dashboard/i }));
    await waitFor(() => expect(mocks.post).toHaveBeenCalledWith('/auth/welcome-complete'));
    await waitFor(() => expect(refreshUser).toHaveBeenCalledOnce());
  });

  it('does not show again after the persisted completion state is true', () => {
    mocks.auth = { user: { full_name: 'A. Customer', role: 'CUSTOMER', welcome_completed: true }, refreshUser: vi.fn() };
    render(<FirstLoginWelcome />);
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });
});
