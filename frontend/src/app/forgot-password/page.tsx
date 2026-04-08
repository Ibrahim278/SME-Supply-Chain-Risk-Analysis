'use client';

import { useState } from 'react';
import Link from 'next/link';
import { KeyRound, Mail } from 'lucide-react';
import { authAPI } from '@/lib/api';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState('');
  const [submitted, setSubmitted] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsLoading(true);
    setError('');
    try {
      await authAPI.forgotPassword(email);
      setSubmitted(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Something went wrong');
    }
    setIsLoading(false);
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-50 via-indigo-50/30 to-slate-50 flex items-center justify-center p-4">
      <Card className="w-full max-w-md bg-white/80 border-slate-200 backdrop-blur-sm shadow-2xl shadow-indigo-500/5">
        <CardHeader className="text-center">
          <KeyRound className="w-10 h-10 text-indigo-500 mx-auto mb-3" />
          <CardTitle className="text-2xl text-slate-800">Forgot Password</CardTitle>
          <CardDescription className="text-slate-500">
            Enter your email and we will send a reset link
          </CardDescription>
        </CardHeader>
        <CardContent>
          {submitted ? (
            <div className="text-center space-y-4">
              <Mail className="w-12 h-12 text-indigo-500 mx-auto" />
              <p className="text-slate-600">
                If that email is registered, a password reset link has been sent.
                Check your inbox (and spam folder).
              </p>
              <Link href="/login" className="text-indigo-500 hover:text-indigo-600 text-sm underline">
                Back to login
              </Link>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="space-y-4">
              {error && (
                <p className="text-sm text-red-600 bg-red-50 border border-red-200 rounded-md px-3 py-2">
                  {error}
                </p>
              )}
              <div className="space-y-2">
                <Label className="text-slate-700">Email address</Label>
                <Input
                  type="email"
                  value={email}
                  onChange={e => setEmail(e.target.value)}
                  required
                  autoComplete="email"
                  placeholder="you@company.com"
                  className="bg-white border-slate-200 text-slate-800"
                />
              </div>
              <Button
                type="submit"
                disabled={isLoading}
                className="w-full bg-indigo-600 hover:bg-indigo-500"
              >
                {isLoading ? 'Sending…' : 'Send Reset Link'}
              </Button>
              <p className="text-center text-sm text-slate-500">
                <Link href="/login" className="text-indigo-500 hover:text-indigo-600">
                  Back to login
                </Link>
              </p>
            </form>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
