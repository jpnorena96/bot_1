import React, { useState, useEffect } from 'react';
import { Globe, CheckCircle, ArrowRight, Menu, X, Sparkles, Target, Shield, Users, Upload, FileText, LogOut, User, Lock, Mail, Calendar, Download, Eye, Check, AlertCircle, Home } from 'lucide-react';

const VisaSystem = () => {
  // Estado de autenticación
  const [currentView, setCurrentView] = useState('landing'); // landing, login, register, client-dashboard, admin-dashboard
  const [user, setUser] = useState(null);
  
  // Base de datos simulada en memoria
  const [users, setUsers] = useState([
    { id: 1, email: 'admin@xiomara.com', password: 'admin123', role: 'admin', name: 'Xiomara Florez' },
    { id: 2, email: 'cliente@test.com', password: 'cliente123', role: 'client', name: 'Juan Pérez', country: 'USA', process: 'B1/B2 Básico', status: 'in-progress' }
  ]);
  
  const [processes, setProcesses] = useState([
    {
      id: 1,
      clientId: 2,
      country: 'USA',
      processType: 'B1/B2 Básico',
      status: 'in-progress',
      documents: [
        { name: 'Pasaporte', required: true, uploaded: true, file: 'pasaporte.pdf', date: '2025-01-15' },
        { name: 'Formulario DS-160', required: true, uploaded: false, file: null, date: null },
        { name: 'Foto 5x5cm', required: true, uploaded: true, file: 'foto.jpg', date: '2025-01-16' },
        { name: 'Carta de Empleo', required: true, uploaded: false, file: null, date: null },
        { name: 'Estados de Cuenta', required: true, uploaded: false, file: null, date: null },
      ]
    }
  ]);

  // Estado del formulario
  const [loginForm, setLoginForm] = useState({ email: '', password: '' });
  const [registerForm, setRegisterForm] = useState({ name: '', email: '', password: '', confirmPassword: '' });
  const [error, setError] = useState('');
  const [isMenuOpen, setIsMenuOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);

  useEffect(() => {
    const handleScroll = () => setScrolled(window.scrollY > 50);
    window.addEventListener('scroll', handleScroll);
    return () => window.removeEventListener('scroll', handleScroll);
  }, []);

  // Funciones de autenticación
  const handleLogin = (e) => {
    e.preventDefault();
    setError('');
    
    const foundUser = users.find(u => u.email === loginForm.email && u.password === loginForm.password);
    
    if (foundUser) {
      setUser(foundUser);
      setCurrentView(foundUser.role === 'admin' ? 'admin-dashboard' : 'client-dashboard');
      setLoginForm({ email: '', password: '' });
    } else {
      setError('Credenciales incorrectas');
    }
  };

  const handleRegister = (e) => {
    e.preventDefault();
    setError('');
    
    if (registerForm.password !== registerForm.confirmPassword) {
      setError('Las contraseñas no coinciden');
      return;
    }
    
    if (users.find(u => u.email === registerForm.email)) {
      setError('Este email ya está registrado');
      return;
    }
    
    const newUser = {
      id: users.length + 1,
      email: registerForm.email,
      password: registerForm.password,
      name: registerForm.name,
      role: 'client',
      country: null,
      process: null,
      status: 'pending'
    };
    
    setUsers([...users, newUser]);
    setUser(newUser);
    setCurrentView('client-dashboard');
    setRegisterForm({ name: '', email: '', password: '', confirmPassword: '' });
  };

  const handleLogout = () => {
    setUser(null);
    setCurrentView('landing');
  };

  const scrollToSection = (id) => {
    document.getElementById(id)?.scrollIntoView({ behavior: 'smooth' });
    setIsMenuOpen(false);
  };

  const handleFileUpload = (processId, docIndex) => {
    // Simulación de carga de archivo
    const fileName = prompt('Nombre del archivo (ejemplo: documento.pdf)');
    if (fileName) {
      setProcesses(prev => prev.map(proc => {
        if (proc.id === processId) {
          const newDocs = [...proc.documents];
          newDocs[docIndex] = {
            ...newDocs[docIndex],
            uploaded: true,
            file: fileName,
            date: new Date().toISOString().split('T')[0]
          };
          return { ...proc, documents: newDocs };
        }
        return proc;
      }));
    }
  };

  // ========== LANDING PAGE ==========
  const LandingPage = () => (
    <div className="min-h-screen bg-gradient-to-br from-slate-900 via-blue-900 to-slate-900 text-white">
      {/* Navigation */}
      <nav className={`fixed w-full z-50 transition-all duration-300 ${scrolled ? 'bg-slate-900/95 backdrop-blur-lg shadow-xl' : 'bg-transparent'}`}>
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex justify-between items-center h-20">
            <div className="flex items-center space-x-3">
              <Globe className="w-8 h-8 text-amber-400" />
              <span className="text-2xl font-bold bg-gradient-to-r from-amber-400 to-amber-200 bg-clip-text text-transparent">
                Xiomara Florez
              </span>
            </div>
            
            <div className="hidden md:flex items-center space-x-8">
              {['Inicio', 'Servicios', 'Sobre Mí'].map((item) => (
                <button
                  key={item}
                  onClick={() => scrollToSection(item.toLowerCase().replace(' ', '-'))}
                  className="text-gray-300 hover:text-amber-400 transition-colors duration-300 font-medium"
                >
                  {item}
                </button>
              ))}
              <button
                onClick={() => setCurrentView('login')}
                className="bg-amber-500 hover:bg-amber-600 text-white px-6 py-2 rounded-lg font-semibold transition-all duration-300"
              >
                Iniciar Sesión
              </button>
            </div>

            <button onClick={() => setIsMenuOpen(!isMenuOpen)} className="md:hidden">
              {isMenuOpen ? <X className="w-6 h-6" /> : <Menu className="w-6 h-6" />}
            </button>
          </div>
        </div>

        {isMenuOpen && (
          <div className="md:hidden bg-slate-800/95 backdrop-blur-lg">
            <div className="px-4 py-6 space-y-4">
              {['Inicio', 'Servicios', 'Sobre Mí'].map((item) => (
                <button
                  key={item}
                  onClick={() => scrollToSection(item.toLowerCase().replace(' ', '-'))}
                  className="block w-full text-left text-gray-300 hover:text-amber-400 transition-colors py-2"
                >
                  {item}
                </button>
              ))}
              <button
                onClick={() => setCurrentView('login')}
                className="w-full bg-amber-500 hover:bg-amber-600 text-white px-6 py-2 rounded-lg font-semibold transition-all duration-300"
              >
                Iniciar Sesión
              </button>
            </div>
          </div>
        )}
      </nav>

      {/* Hero Section */}
      <section id="inicio" className="pt-32 pb-20 px-4 sm:px-6 lg:px-8">
        <div className="max-w-7xl mx-auto">
          <div className="text-center max-w-4xl mx-auto">
            <div className="inline-flex items-center space-x-2 bg-amber-500/10 border border-amber-500/30 rounded-full px-6 py-2 mb-8">
              <Sparkles className="w-4 h-4 text-amber-400" />
              <span className="text-amber-400 text-sm font-medium">Tu Socia Estratégica en Movilidad Global</span>
            </div>
            
            <h1 className="text-5xl md:text-7xl font-bold mb-6 leading-tight">
              Convierte tus metas
              <span className="block bg-gradient-to-r from-amber-400 to-amber-200 bg-clip-text text-transparent">
                globales en realidad
              </span>
            </h1>
            
            <p className="text-xl text-gray-300 mb-12 leading-relaxed">
              Sistema integral de gestión de visas con seguimiento en tiempo real. 
              Carga tus documentos de forma segura y mantén el control total de tu proceso.
            </p>

            <div className="flex flex-col sm:flex-row gap-4 justify-center">
              <button 
                onClick={() => setCurrentView('register')}
                className="group bg-gradient-to-r from-amber-500 to-amber-600 hover:from-amber-600 hover:to-amber-700 text-white px-8 py-4 rounded-lg font-semibold transition-all duration-300 shadow-xl hover:shadow-2xl hover:scale-105 flex items-center justify-center space-x-2"
              >
                <span>Crear Cuenta</span>
                <ArrowRight className="w-5 h-5 group-hover:translate-x-1 transition-transform" />
              </button>
              
              <button 
                onClick={() => setCurrentView('login')}
                className="bg-white/10 backdrop-blur-sm hover:bg-white/20 text-white px-8 py-4 rounded-lg font-semibold transition-all duration-300 border border-white/20"
              >
                Ya tengo cuenta
              </button>
            </div>
          </div>

          {/* Stats */}
          <div className="grid md:grid-cols-3 gap-8 mt-20 max-w-4xl mx-auto">
            {[
              { icon: Target, label: 'Gestión Digital', desc: 'Carga y organiza tus documentos' },
              { icon: Shield, label: 'Seguimiento 24/7', desc: 'Monitorea tu proceso en tiempo real' },
              { icon: Users, label: 'Soporte Experto', desc: 'Equipo internacional a tu servicio' }
            ].map((stat, i) => (
              <div key={i} className="bg-white/5 backdrop-blur-sm rounded-xl p-6 border border-white/10 hover:border-amber-500/30 transition-all duration-300">
                <stat.icon className="w-10 h-10 text-amber-400 mb-4" />
                <h3 className="text-lg font-semibold mb-2">{stat.label}</h3>
                <p className="text-gray-400 text-sm">{stat.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Services Preview */}
      <section id="servicios" className="py-20 px-4 sm:px-6 lg:px-8">
        <div className="max-w-7xl mx-auto text-center">
          <h2 className="text-4xl md:text-5xl font-bold mb-6">Países que Atendemos</h2>
          <div className="grid md:grid-cols-3 gap-8 mt-12">
            {[
              { flag: '🇺🇸', country: 'Estados Unidos', services: 'B1/B2, F-1, E-2' },
              { flag: '🇨🇦', country: 'Canadá', services: 'Turista, Estudio, Express Entry' },
              { flag: '🇪🇸', country: 'España', services: 'No Lucrativa, Nómada Digital' }
            ].map((item, i) => (
              <div key={i} className="bg-white/5 backdrop-blur-sm rounded-xl p-8 border border-white/10 hover:border-amber-500/30 transition-all">
                <div className="text-6xl mb-4">{item.flag}</div>
                <h3 className="text-2xl font-bold mb-2">{item.country}</h3>
                <p className="text-gray-400">{item.services}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* About */}
      <section id="sobre-mí" className="py-20 px-4 sm:px-6 lg:px-8 bg-gradient-to-b from-transparent to-slate-900/50">
        <div className="max-w-4xl mx-auto text-center">
          <h2 className="text-4xl md:text-5xl font-bold mb-6">Sistema Profesional</h2>
          <p className="text-xl text-gray-300 leading-relaxed">
            Plataforma integral para la gestión de procesos migratorios con seguimiento en tiempo real, 
            carga segura de documentos y comunicación directa con tu asesor.
          </p>
        </div>
      </section>
    </div>
  );

  // ========== LOGIN PAGE ==========
  const LoginPage = () => (
    <div className="min-h-screen bg-gradient-to-br from-slate-900 via-blue-900 to-slate-900 text-white flex items-center justify-center px-4">
      <div className="max-w-md w-full">
        <div className="text-center mb-8">
          <Globe className="w-16 h-16 text-amber-400 mx-auto mb-4" />
          <h1 className="text-3xl font-bold mb-2">Iniciar Sesión</h1>
          <p className="text-gray-400">Accede a tu panel de control</p>
        </div>

        <div className="bg-white/10 backdrop-blur-lg rounded-2xl p-8 border border-white/20">
          <form onSubmit={handleLogin} className="space-y-6">
            <div>
              <label className="block text-sm font-medium mb-2">Email</label>
              <div className="relative">
                <Mail className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-gray-400" />
                <input
                  type="email"
                  value={loginForm.email}
                  onChange={(e) => setLoginForm({...loginForm, email: e.target.value})}
                  className="w-full bg-white/5 border border-white/10 rounded-lg pl-12 pr-4 py-3 focus:border-amber-500 focus:outline-none transition-colors"
                  placeholder="tu@email.com"
                  required
                />
              </div>
            </div>

            <div>
              <label className="block text-sm font-medium mb-2">Contraseña</label>
              <div className="relative">
                <Lock className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-gray-400" />
                <input
                  type="password"
                  value={loginForm.password}
                  onChange={(e) => setLoginForm({...loginForm, password: e.target.value})}
                  className="w-full bg-white/5 border border-white/10 rounded-lg pl-12 pr-4 py-3 focus:border-amber-500 focus:outline-none transition-colors"
                  placeholder="••••••••"
                  required
                />
              </div>
            </div>

            {error && (
              <div className="bg-red-500/10 border border-red-500/50 rounded-lg p-3 text-red-400 text-sm">
                {error}
              </div>
            )}

            <button
              type="submit"
              className="w-full bg-gradient-to-r from-amber-500 to-amber-600 hover:from-amber-600 hover:to-amber-700 text-white py-3 rounded-lg font-semibold transition-all duration-300 shadow-xl"
            >
              Iniciar Sesión
            </button>
          </form>

          <div className="mt-6 text-center space-y-3">
            <p className="text-gray-400 text-sm">¿No tienes cuenta?</p>
            <button
              onClick={() => setCurrentView('register')}
              className="text-amber-400 hover:text-amber-300 font-medium"
            >
              Crear cuenta nueva
            </button>
          </div>

          <div className="mt-8 pt-6 border-t border-white/10">
            <button
              onClick={() => setCurrentView('landing')}
              className="w-full text-gray-400 hover:text-white transition-colors flex items-center justify-center space-x-2"
            >
              <ArrowRight className="w-4 h-4 rotate-180" />
              <span>Volver al inicio</span>
            </button>
          </div>

          <div className="mt-6 p-4 bg-blue-500/10 border border-blue-500/30 rounded-lg">
            <p className="text-xs text-blue-300 font-semibold mb-2">Cuentas de prueba:</p>
            <p className="text-xs text-gray-400">Admin: admin@xiomara.com / admin123</p>
            <p className="text-xs text-gray-400">Cliente: cliente@test.com / cliente123</p>
          </div>
        </div>
      </div>
    </div>
  );

  // ========== REGISTER PAGE ==========
  const RegisterPage = () => (
    <div className="min-h-screen bg-gradient-to-br from-slate-900 via-blue-900 to-slate-900 text-white flex items-center justify-center px-4 py-12">
      <div className="max-w-md w-full">
        <div className="text-center mb-8">
          <Globe className="w-16 h-16 text-amber-400 mx-auto mb-4" />
          <h1 className="text-3xl font-bold mb-2">Crear Cuenta</h1>
          <p className="text-gray-400">Comienza tu proceso migratorio</p>
        </div>

        <div className="bg-white/10 backdrop-blur-lg rounded-2xl p-8 border border-white/20">
          <form onSubmit={handleRegister} className="space-y-6">
            <div>
              <label className="block text-sm font-medium mb-2">Nombre Completo</label>
              <div className="relative">
                <User className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-gray-400" />
                <input
                  type="text"
                  value={registerForm.name}
                  onChange={(e) => setRegisterForm({...registerForm, name: e.target.value})}
                  className="w-full bg-white/5 border border-white/10 rounded-lg pl-12 pr-4 py-3 focus:border-amber-500 focus:outline-none transition-colors"
                  placeholder="Juan Pérez"
                  required
                />
              </div>
            </div>

            <div>
              <label className="block text-sm font-medium mb-2">Email</label>
              <div className="relative">
                <Mail className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-gray-400" />
                <input
                  type="email"
                  value={registerForm.email}
                  onChange={(e) => setRegisterForm({...registerForm, email: e.target.value})}
                  className="w-full bg-white/5 border border-white/10 rounded-lg pl-12 pr-4 py-3 focus:border-amber-500 focus:outline-none transition-colors"
                  placeholder="tu@email.com"
                  required
                />
              </div>
            </div>

            <div>
              <label className="block text-sm font-medium mb-2">Contraseña</label>
              <div className="relative">
                <Lock className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-gray-400" />
                <input
                  type="password"
                  value={registerForm.password}
                  onChange={(e) => setRegisterForm({...registerForm, password: e.target.value})}
                  className="w-full bg-white/5 border border-white/10 rounded-lg pl-12 pr-4 py-3 focus:border-amber-500 focus:outline-none transition-colors"
                  placeholder="••••••••"
                  required
                />
              </div>
            </div>

            <div>
              <label className="block text-sm font-medium mb-2">Confirmar Contraseña</label>
              <div className="relative">
                <Lock className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-gray-400" />
                <input
                  type="password"
                  value={registerForm.confirmPassword}
                  onChange={(e) => setRegisterForm({...registerForm, confirmPassword: e.target.value})}
                  className="w-full bg-white/5 border border-white/10 rounded-lg pl-12 pr-4 py-3 focus:border-amber-500 focus:outline-none transition-colors"
                  placeholder="••••••••"
                  required
                />
              </div>
            </div>

            {error && (
              <div className="bg-red-500/10 border border-red-500/50 rounded-lg p-3 text-red-400 text-sm">
                {error}
              </div>
            )}

            <button
              type="submit"
              className="w-full bg-gradient-to-r from-amber-500 to-amber-600 hover:from-amber-600 hover:to-amber-700 text-white py-3 rounded-lg font-semibold transition-all duration-300 shadow-xl"
            >
              Crear Cuenta
            </button>
          </form>

          <div className="mt-6 text-center">
            <p className="text-gray-400 text-sm mb-3">¿Ya tienes cuenta?</p>
            <button
              onClick={() => setCurrentView('login')}
              className="text-amber-400 hover:text-amber-300 font-medium"
            >
              Iniciar sesión
            </button>
          </div>

          <div className="mt-8 pt-6 border-t border-white/10">
            <button
              onClick={() => setCurrentView('landing')}
              className="w-full text-gray-400 hover:text-white transition-colors flex items-center justify-center space-x-2"
            >
              <ArrowRight className="w-4 h-4 rotate-180" />
              <span>Volver al inicio</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );

  // ========== CLIENT DASHBOARD ==========
  const ClientDashboard = () => {
    const clientProcesses = processes.filter(p => p.clientId === user.id);
    const currentProcess = clientProcesses[0];

    return (
      <div className="min-h-screen bg-gradient-to-br from-slate-900 via-blue-900 to-slate-900 text-white">
        {/* Header */}
        <nav className="bg-slate-900/95 backdrop-blur-lg shadow-xl border-b border-white/10">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
            <div className="flex justify-between items-center h-16">
              <div className="flex items-center space-x-3">
                <Globe className="w-8 h-8 text-amber-400" />
                <span className="text-xl font-bold">Panel de Cliente</span>
              </div>
              <div className="flex items-center space-x-4">
                <div className="text-right hidden sm:block">
                  <p className="text-sm font-medium">{user.name}</p>
                  <p className="text-xs text-gray-400">{user.email}</p>
                </div>
                <button
                  onClick={handleLogout}
                  className="flex items-center space-x-2 bg-red-500/20 hover:bg-red-500/30 text-red-400 px-4 py-2 rounded-lg transition-colors"
                >
                  <LogOut className="w-4 h-4" />
                  <span className="hidden sm:inline">Salir</span>
                </button>
              </div>
            </div>
          </div>
        </nav>

        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
          {/* Welcome */}
          <div className="mb-8">
            <h1 className="text-3xl font-bold mb-2">¡Bienvenido, {user.name}!</h1>
            <p className="text-gray-400">Aquí puedes gestionar tus documentos y seguir el progreso de tu proceso</p>
          </div>

          {currentProcess ? (
            <>
              {/* Process Info */}
              <div className="bg-white/10 backdrop-blur-lg rounded-2xl p-6 border border-white/20 mb-8">
                <div className="flex flex-col md:flex-row md:items-center md:justify-between mb-6">
                  <div>
                    <h2 className="text-2xl font-bold mb-2">{currentProcess.country} - {currentProcess.processType}</h2>
                    <div className="flex items-center space-x-2">
                      <div className={`w-3 h-3 rounded-full ${currentProcess.status === 'in-progress' ? 'bg-yellow-400' : 'bg-green-400'}`}></div>
                      <span className="text-sm text-gray-400">
                        {currentProcess.status === 'in-progress' ? 'En Proceso' : 'Completado'}
                      </span>
                    </div>
                  </div>
                  <div className="mt-4 md:mt-0">
                    <div className="text-center bg-amber-500/20 rounded-lg px-6 py-3 border border-amber-500/30">
                      <p className="text-sm text-gray-400 mb-1">Progreso</p>
                      <p className="text-3xl font-bold text-amber-400">
                        {Math.round((currentProcess.documents.filter(d => d.uploaded).length / currentProcess.documents.length) * 100)}%
                      </p>
                    </div>
                  </div>
                </div>

                {/* Progress Bar */}
                <div className="w-full bg-white/5 rounded-full h-2">
                  <div 
                    className="bg-gradient-to-r from-amber-500 to-amber-600 h-2 rounded-full transition-all duration-500"
                    style={{ width: `${(currentProcess.documents.filter(d => d.uploaded).length / currentProcess.documents.length) * 100}%` }}
                  ></div>
                </div>
              </div>

              {/* Documents List */}
              <div className="bg-white/10 backdrop-blur-lg rounded-2xl p-6 border border-white/20">
                <h3 className="text-xl font-bold mb-6">Documentos Requeridos</h3>
                
                <div className="space-y-4">
                  {currentProcess.documents.map((doc, index) => (
                    <div 
                      key={index}
                      className={`bg-white/5 rounded-xl p-4 border transition-all ${
                        doc.uploaded 
                          ? 'border-green-500/30 bg-green-500/5' 
                          : 'border-white/10 hover:border-amber-500/30'
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <div className="flex items-center space-x-4 flex-1">
                          <div className={`w-12 h-12 rounded-lg flex items-center justify-center ${
                            doc.uploaded ? 'bg-green-500/20' : 'bg-amber-500/20'
                          }`}>
                            {doc.uploaded ? (
                              <Check className="w-6 h-6 text-green-400" />
                            ) : (
                              <FileText className="w-6 h-6 text-amber-400" />
                            )}
                          </div>
                          
                          <div className="flex-1">
                            <h4 className="font-semibold mb-1">{doc.name}</h4>
                            {doc.uploaded ? (
                              <div className="flex items-center space-x-3 text-sm text-gray-400">
                                <span className="flex items-center space-x-1">
                                  <Calendar className="w-4 h-4" />
                                  <span>{doc.date}</span>
                                </span>
                                <span className="text-green-400">• {doc.file}</span>
                              </div>
                            ) : (
                              <p className="text-sm text-gray-400">Pendiente de subir</p>
                            )}
                          </div>
                        </div>

                        <div className="flex items-center space-x-2">
                          {doc.uploaded ? (
                            <>
                              <button className="p-2 bg-blue-500/20 hover:bg-blue-500/30 rounded-lg transition-colors">
                                <Eye className="w-5 h-5 text-blue-400" />
                              </button>
                              <button className="p-2 bg-green-500/20 hover:bg-green-500/30 rounded-lg transition-colors">
                                <Download className="w-5 h-5 text-green-400" />
                              </button>
                            </>
                          ) : (
                            <button
                              onClick={() => handleFileUpload(currentProcess.id, index)}
                              className="flex items-center space-x-2 bg-amber-500 hover:bg-amber-600 text-white px-4 py-2 rounded-lg transition-colors font-medium"
                            >
                              <Upload className="w-4 h-4" />
                              <span>Subir</span>
                            </button>
                          )}
                        </div>
                      </div>
                    </div>
                  ))}
                </div>

                {currentProcess.documents.every(d => d.uploaded) && (
                  <div className="mt-6 bg-green-500/10 border border-green-500/30 rounded-xl p-4">
                    <div className="flex items-center space-x-3">
                      <CheckCircle className="w-6 h-6 text-green-400" />
                      <div>
                        <h4 className="font-semibold text-green-400">¡Documentos Completos!</h4>
                        <p className="text-sm text-gray-400">Nuestro equipo revisará tu información pronto.</p>
                      </div>
                    </div>
                  </div>
                )}
              </div>
            </>
          ) : (
            <div className="bg-white/10 backdrop-blur-lg rounded-2xl p-12 border border-white/20 text-center">
              <AlertCircle className="w-16 h-16 text-amber-400 mx-auto mb-4" />
              <h3 className="text-2xl font-bold mb-2">Sin Procesos Activos</h3>
              <p className="text-gray-400 mb-6">Aún no tienes procesos asignados. Contacta con tu asesor para comenzar.</p>
              <button className="bg-gradient-to-r from-amber-500 to-amber-600 hover:from-amber-600 hover:to-amber-700 text-white px-8 py-3 rounded-lg font-semibold transition-all duration-300">
                Contactar Asesor
              </button>
            </div>
          )}
        </div>
      </div>
    );
  };

  // ========== ADMIN DASHBOARD ==========
  const AdminDashboard = () => {
    const [selectedClient, setSelectedClient] = useState(null);
    const clients = users.filter(u => u.role === 'client');

    return (
      <div className="min-h-screen bg-gradient-to-br from-slate-900 via-blue-900 to-slate-900 text-white">
        {/* Header */}
        <nav className="bg-slate-900/95 backdrop-blur-lg shadow-xl border-b border-white/10">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
            <div className="flex justify-between items-center h-16">
              <div className="flex items-center space-x-3">
                <Globe className="w-8 h-8 text-amber-400" />
                <span className="text-xl font-bold">Panel de Administración</span>
              </div>
              <div className="flex items-center space-x-4">
                <div className="text-right hidden sm:block">
                  <p className="text-sm font-medium">{user.name}</p>
                  <p className="text-xs text-amber-400">Administrador</p>
                </div>
                <button
                  onClick={handleLogout}
                  className="flex items-center space-x-2 bg-red-500/20 hover:bg-red-500/30 text-red-400 px-4 py-2 rounded-lg transition-colors"
                >
                  <LogOut className="w-4 h-4" />
                  <span className="hidden sm:inline">Salir</span>
                </button>
              </div>
            </div>
          </div>
        </nav>

        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
          {/* Stats */}
          <div className="grid md:grid-cols-4 gap-6 mb-8">
            {[
              { label: 'Total Clientes', value: clients.length, icon: Users, color: 'blue' },
              { label: 'Procesos Activos', value: processes.length, icon: FileText, color: 'amber' },
              { label: 'Completados', value: processes.filter(p => p.status === 'completed').length, icon: CheckCircle, color: 'green' },
              { label: 'En Progreso', value: processes.filter(p => p.status === 'in-progress').length, icon: Calendar, color: 'yellow' }
            ].map((stat, i) => (
              <div key={i} className="bg-white/10 backdrop-blur-lg rounded-xl p-6 border border-white/20">
                <div className={`w-12 h-12 bg-${stat.color}-500/20 rounded-lg flex items-center justify-center mb-4`}>
                  <stat.icon className={`w-6 h-6 text-${stat.color}-400`} />
                </div>
                <p className="text-gray-400 text-sm mb-1">{stat.label}</p>
                <p className="text-3xl font-bold">{stat.value}</p>
              </div>
            ))}
          </div>

          {/* Clients List */}
          <div className="bg-white/10 backdrop-blur-lg rounded-2xl p-6 border border-white/20">
            <h2 className="text-2xl font-bold mb-6">Clientes</h2>
            
            <div className="space-y-4">
              {clients.map((client) => {
                const clientProcess = processes.find(p => p.clientId === client.id);
                const docsUploaded = clientProcess ? clientProcess.documents.filter(d => d.uploaded).length : 0;
                const totalDocs = clientProcess ? clientProcess.documents.length : 0;

                return (
                  <div 
                    key={client.id}
                    className="bg-white/5 rounded-xl p-4 border border-white/10 hover:border-amber-500/30 transition-all cursor-pointer"
                    onClick={() => setSelectedClient(selectedClient?.id === client.id ? null : client)}
                  >
                    <div className="flex items-center justify-between">
                      <div className="flex items-center space-x-4 flex-1">
                        <div className="w-12 h-12 bg-gradient-to-br from-amber-500 to-amber-600 rounded-full flex items-center justify-center font-bold text-white">
                          {client.name.charAt(0)}
                        </div>
                        
                        <div className="flex-1">
                          <h3 className="font-semibold mb-1">{client.name}</h3>
                          <p className="text-sm text-gray-400">{client.email}</p>
                        </div>
                      </div>

                      <div className="flex items-center space-x-4">
                        {clientProcess && (
                          <>
                            <div className="text-right hidden sm:block">
                              <p className="text-sm font-medium">{clientProcess.country} - {clientProcess.processType}</p>
                              <p className="text-xs text-gray-400">{docsUploaded}/{totalDocs} documentos</p>
                            </div>
                            <div className="w-16 h-16 relative">
                              <svg className="w-16 h-16 transform -rotate-90">
                                <circle cx="32" cy="32" r="28" stroke="currentColor" strokeWidth="4" fill="none" className="text-white/10" />
                                <circle 
                                  cx="32" 
                                  cy="32" 
                                  r="28" 
                                  stroke="currentColor" 
                                  strokeWidth="4" 
                                  fill="none" 
                                  className="text-amber-400"
                                  strokeDasharray={`${2 * Math.PI * 28}`}
                                  strokeDashoffset={`${2 * Math.PI * 28 * (1 - docsUploaded / totalDocs)}`}
                                  style={{ transition: 'stroke-dashoffset 0.5s' }}
                                />
                              </svg>
                              <span className="absolute inset-0 flex items-center justify-center text-xs font-bold">
                                {Math.round((docsUploaded / totalDocs) * 100)}%
                              </span>
                            </div>
                          </>
                        )}
                      </div>
                    </div>

                    {selectedClient?.id === client.id && clientProcess && (
                      <div className="mt-6 pt-6 border-t border-white/10">
                        <h4 className="font-semibold mb-4 text-amber-400">Documentos del Cliente</h4>
                        <div className="space-y-3">
                          {clientProcess.documents.map((doc, idx) => (
                            <div key={idx} className="flex items-center justify-between bg-white/5 rounded-lg p-3">
                              <div className="flex items-center space-x-3">
                                {doc.uploaded ? (
                                  <CheckCircle className="w-5 h-5 text-green-400" />
                                ) : (
                                  <AlertCircle className="w-5 h-5 text-yellow-400" />
                                )}
                                <div>
                                  <p className="font-medium text-sm">{doc.name}</p>
                                  {doc.uploaded && (
                                    <p className="text-xs text-gray-400">{doc.file} • {doc.date}</p>
                                  )}
                                </div>
                              </div>
                              {doc.uploaded && (
                                <div className="flex items-center space-x-2">
                                  <button className="p-2 bg-blue-500/20 hover:bg-blue-500/30 rounded-lg transition-colors">
                                    <Eye className="w-4 h-4 text-blue-400" />
                                  </button>
                                  <button className="p-2 bg-green-500/20 hover:bg-green-500/30 rounded-lg transition-colors">
                                    <Download className="w-4 h-4 text-green-400" />
                                  </button>
                                </div>
                              )}
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      </div>
    );
  };

  // ========== RENDER ==========
  return (
    <>
      {currentView === 'landing' && <LandingPage />}
      {currentView === 'login' && <LoginPage />}
      {currentView === 'register' && <RegisterPage />}
      {currentView === 'client-dashboard' && <ClientDashboard />}
      {currentView === 'admin-dashboard' && <AdminDashboard />}
    </>
  );
};

export default VisaSystem;