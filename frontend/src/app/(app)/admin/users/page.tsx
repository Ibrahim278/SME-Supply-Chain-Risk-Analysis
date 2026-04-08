'use client';

import { useEffect, useState } from 'react';
import { Key } from 'lucide-react';
import { useAuth } from '@/lib/auth';
import { usersAPI } from '@/lib/api';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';

interface User {
  id: string;
  email: string;
  full_name: string;
  role: string;
  is_active: boolean;
  created_at: string;
}

export default function AdminUsersPage() {
  const { token, user: currentUser } = useAuth();
  const [users, setUsers] = useState<User[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [showCreate, setShowCreate] = useState(false);
  const [resetUserId, setResetUserId] = useState<string | null>(null);
  const [form, setForm] = useState({ email: '', password: '', full_name: '', role: 'user' });
  const [newPassword, setNewPassword] = useState('');
  const [error, setError] = useState('');
  const [resetMsg, setResetMsg] = useState('');

  const fetchUsers = async () => {
    if (!token) return;
    try {
      const data = await usersAPI.list(token);
      setUsers(data);
    } catch { /* ignore */ }
    setIsLoading(false);
  };

  useEffect(() => { fetchUsers(); }, [token]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) return;
    setError('');
    try {
      await usersAPI.create(token, form);
      setShowCreate(false);
      setForm({ email: '', password: '', full_name: '', role: 'user' });
      fetchUsers();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create user');
    }
  };

  const toggleActive = async (user: User) => {
    if (!token) return;
    try {
      await usersAPI.update(token, user.id, { is_active: !user.is_active });
      fetchUsers();
    } catch { /* ignore */ }
  };

  const handleResetPassword = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !resetUserId) return;
    setResetMsg('');
    setError('');
    try {
      await usersAPI.resetPassword(token, resetUserId, newPassword);
      setResetMsg('Password reset successfully');
      setNewPassword('');
      setTimeout(() => { setResetUserId(null); setResetMsg(''); }, 1500);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to reset password');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold text-slate-800">User Management</h1>
          <p className="text-slate-500 mt-1">Manage SME client accounts and admin users</p>
        </div>
        <Dialog open={showCreate} onOpenChange={setShowCreate}>
          <DialogTrigger asChild>
            <Button className="bg-gradient-to-r from-indigo-600 to-indigo-500 hover:from-indigo-500 hover:to-indigo-400 shadow-lg shadow-indigo-500/20">
              + Add User
            </Button>
          </DialogTrigger>
          <DialogContent className="bg-white border-slate-200">
            <DialogHeader>
              <DialogTitle className="text-slate-800">Create New User</DialogTitle>
            </DialogHeader>
            <form onSubmit={handleCreate} className="space-y-4">
              {error && <p className="text-sm text-red-500">{error}</p>}
              <div className="space-y-2">
                <Label className="text-slate-700">Full Name</Label>
                <Input value={form.full_name} onChange={e => setForm({ ...form, full_name: e.target.value })} required className="bg-white border-slate-200 text-slate-800" />
              </div>
              <div className="space-y-2">
                <Label className="text-slate-700">Email</Label>
                <Input type="email" value={form.email} onChange={e => setForm({ ...form, email: e.target.value })} required className="bg-white border-slate-200 text-slate-800" />
              </div>
              <div className="space-y-2">
                <Label className="text-slate-700">Password</Label>
                <Input type="password" value={form.password} onChange={e => setForm({ ...form, password: e.target.value })} required minLength={8} className="bg-white border-slate-200 text-slate-800" />
              </div>
              <div className="space-y-2">
                <Label className="text-slate-700">Role</Label>
                <select value={form.role} onChange={e => setForm({ ...form, role: e.target.value })} className="flex h-10 w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-sm text-slate-800">
                  <option value="user">User (SME Client)</option>
                  <option value="admin">Admin</option>
                </select>
              </div>
              <Button type="submit" className="w-full bg-indigo-600 hover:bg-indigo-500">Create User</Button>
            </form>
          </DialogContent>
        </Dialog>
      </div>

      {/* Reset Password Dialog */}
      <Dialog open={!!resetUserId} onOpenChange={(open) => { if (!open) { setResetUserId(null); setResetMsg(''); setError(''); } }}>
        <DialogContent className="bg-white border-slate-200 max-w-sm">
          <DialogHeader>
            <DialogTitle className="text-slate-800">Reset User Password</DialogTitle>
          </DialogHeader>
          <form onSubmit={handleResetPassword} className="space-y-4">
            <p className="text-sm text-slate-500">
              Set a new password for {users.find(u => u.id === resetUserId)?.full_name}
            </p>
            {error && <p className="text-sm text-red-500">{error}</p>}
            {resetMsg && <p className="text-sm text-green-600">{resetMsg}</p>}
            <div className="space-y-2">
              <Label className="text-slate-700">New Password</Label>
              <Input type="password" value={newPassword} onChange={e => setNewPassword(e.target.value)} required minLength={8} className="bg-white border-slate-200 text-slate-800" />
            </div>
            <Button type="submit" className="w-full bg-indigo-600 hover:bg-indigo-500">Reset Password</Button>
          </form>
        </DialogContent>
      </Dialog>

      <Card className="bg-white border-slate-200">
        <CardContent className="pt-6">
          {isLoading ? (
            <div className="space-y-3">
              {[1, 2, 3].map(i => <div key={i} className="h-16 bg-slate-100 rounded-lg animate-pulse" />)}
            </div>
          ) : users.length === 0 ? (
            <p className="text-center py-12 text-slate-500">No users yet</p>
          ) : (
            <div className="space-y-2">
              {users.map(user => {
                const isSelf = currentUser?.id === user.id;
                return (
                  <div key={user.id} className="flex items-center justify-between p-4 rounded-lg bg-slate-50 hover:bg-slate-100 transition-colors">
                    <div className="flex items-center gap-4">
                      <div className={`w-10 h-10 rounded-full flex items-center justify-center text-sm font-bold ${user.role === 'admin' ? 'bg-purple-100 text-purple-600' : 'bg-indigo-100 text-indigo-600'
                        }`}>
                        {user.full_name.split(' ').map(n => n[0]).join('').toUpperCase().slice(0, 2)}
                      </div>
                      <div>
                        <p className="text-slate-800 font-medium">
                          {user.full_name}
                          {isSelf && <span className="ml-1.5 text-xs text-indigo-500 font-normal">(You)</span>}
                        </p>
                        <p className="text-xs text-slate-500">{user.email} · Joined {new Date(user.created_at).toLocaleDateString()}</p>
                      </div>
                    </div>
                    <div className="flex items-center gap-3">
                      <Badge className={`text-xs ${user.role === 'admin' ? 'bg-purple-100 text-purple-600' : 'bg-indigo-100 text-indigo-600'}`}>
                        {user.role.toUpperCase()}
                      </Badge>
                      <Badge className={`text-xs ${user.is_active ? 'bg-green-100 text-green-600' : 'bg-red-100 text-red-600'}`}>
                        {user.is_active ? 'Active' : 'Inactive'}
                      </Badge>
                      {!isSelf && (
                        <Button variant="ghost" size="sm" onClick={() => { setResetUserId(user.id); setNewPassword(''); setError(''); setResetMsg(''); }} className="text-slate-400 hover:text-amber-500 text-xs">
                          <Key className="w-4 h-4 mr-1" />
                          Reset PW
                        </Button>
                      )}
                      {!isSelf && (
                        <Button variant="ghost" size="sm" onClick={() => toggleActive(user)} className="text-slate-400 hover:text-slate-700 text-xs">
                          {user.is_active ? 'Deactivate' : 'Activate'}
                        </Button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
