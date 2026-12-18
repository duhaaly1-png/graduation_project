
import 'package:flutter/material.dart';

import '../../services/api_service.dart';
import '../student/student_dashboard.dart';
import '../admin/admin_dashboard.dart';
import '../instructor/instructor_dashboard.dart';

class LoginView extends StatefulWidget {
  const LoginView({super.key});

  @override
  State<LoginView> createState() => _LoginViewState();
}

class _LoginViewState extends State<LoginView> {
  static const Color navy = Color(0xFF152542);
  static const Color blue = Color(0xFF2563EB);
  static const Color muted = Color(0xFF718096);

  final _codeController = TextEditingController();
  final _passwordController = TextEditingController();

  String _selectedRole = 'student';
  bool _isLoading = false;
  bool _showPassword = false;
  String? _errorMessage;

  Future<void> _login() async {
    if (_isLoading) return;

    final userId = _codeController.text.trim();
    final password = _passwordController.text;

    if (userId.isEmpty || password.isEmpty) {
      setState(() {
        _errorMessage = 'Please enter your university ID and password.';
      });
      return;
    }

    setState(() {
      _isLoading = true;
      _errorMessage = null;
    });

    try {
      final result = await ApiService.login(
        userId: userId,
        password: password,
        role: _selectedRole,
      );

      if (!mounted) return;

      final authenticatedId = result['user_id'] as String;
      final authenticatedRole = result['role'] as String;
      final accessToken = result['access_token'] as String;

      if (authenticatedRole != _selectedRole) {
        throw Exception('Account role does not match.');
      }

      Widget dashboard;

      if (authenticatedRole == 'student') {
        dashboard = StudentDashboard(
          studentId: authenticatedId,
          accessToken: accessToken,
        );
      } else if (authenticatedRole == 'instructor') {
        dashboard = InstructorDashboard(
          instructorId: authenticatedId,
          accessToken: accessToken,
        );
      } else if (authenticatedRole == 'admin') {
        dashboard = const AdminDashboard();
      } else {
        throw Exception('Unsupported account role.');
      }

      Navigator.pushReplacement(
        context,
        MaterialPageRoute(builder: (_) => dashboard),
      );
    } catch (error) {
      if (!mounted) return;

      var message = error.toString();

      if (message.startsWith('Exception: ')) {
        message = message.substring('Exception: '.length);
      }

      setState(() => _errorMessage = message);
    } finally {
      if (mounted) {
        setState(() => _isLoading = false);
      }
    }
  }

  @override
  void dispose() {
    _codeController.dispose();
    _passwordController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: const Color(0xFFF4F7FC),
      body: LayoutBuilder(
        builder: (context, constraints) {
          final isDesktop = constraints.maxWidth >= 850;

          if (isDesktop) {
            return Row(
              children: [
                Expanded(
                  flex: 5,
                  child: _buildBrandPanel(),
                ),
                Expanded(
                  flex: 6,
                  child: _buildLoginPanel(),
                ),
              ],
            );
          }

          return _buildLoginPanel();
        },
      ),
    );
  }

  // ==========================================
  // LEFT BRAND PANEL
  // ==========================================

  Widget _buildBrandPanel() {
    return Container(
      decoration: const BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [
            Color(0xFF101E39),
            Color(0xFF1D3970),
            Color(0xFF2856A5),
          ],
        ),
      ),
      child: Stack(
        children: [
          Positioned(
            top: -100,
            right: -120,
            child: _decorativeCircle(
              340,
              Colors.white.withValues(alpha: 0.04),
            ),
          ),
          Positioned(
            bottom: -130,
            left: -130,
            child: _decorativeCircle(
              360,
              Colors.white.withValues(alpha: 0.05),
            ),
          ),
          Positioned(
            top: 170,
            right: 35,
            child: _decorativeCircle(
              90,
              Colors.white.withValues(alpha: 0.06),
            ),
          ),

          SafeArea(
            child: Padding(
              padding: const EdgeInsets.all(55),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  // LOGO
                  Row(
                    children: [
                      Container(
                        padding: const EdgeInsets.all(13),
                        decoration: BoxDecoration(
                          color: Colors.white.withValues(alpha: 0.13),
                          borderRadius: BorderRadius.circular(16),
                          border: Border.all(
                            color: Colors.white.withValues(alpha: 0.12),
                          ),
                        ),
                        child: const Icon(
                          Icons.school_rounded,
                          size: 34,
                          color: Colors.white,
                        ),
                      ),
                      const SizedBox(width: 14),
                      const Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            'UniMate',
                            style: TextStyle(
                              color: Colors.white,
                              fontSize: 28,
                              fontWeight: FontWeight.bold,
                            ),
                          ),
                          Text(
                            'SMART EDUCATION PLATFORM',
                            style: TextStyle(
                              color: Color(0xFFAFC5E9),
                              fontSize: 10,
                              letterSpacing: 2,
                            ),
                          ),
                        ],
                      ),
                    ],
                  ),

                  const Spacer(),

                  // HERO ICON
                  Container(
                    width: 92,
                    height: 92,
                    decoration: BoxDecoration(
                      color: Colors.white.withValues(alpha: 0.10),
                      borderRadius: BorderRadius.circular(26),
                      border: Border.all(
                        color: Colors.white.withValues(alpha: 0.15),
                      ),
                    ),
                    child: const Icon(
                      Icons.auto_stories_rounded,
                      color: Colors.white,
                      size: 49,
                    ),
                  ),

                  const SizedBox(height: 35),

                  const Text(
                    'Your academic\njourney, simplified.',
                    style: TextStyle(
                      color: Colors.white,
                      fontSize: 43,
                      height: 1.18,
                      fontWeight: FontWeight.bold,
                      letterSpacing: -1,
                    ),
                  ),

                  const SizedBox(height: 22),

                  const Text(
                    'One intelligent platform to manage your courses, track your progress, and unlock your potential.',
                    style: TextStyle(
                      color: Color(0xFFC5D5EF),
                      fontSize: 16,
                      height: 1.7,
                    ),
                  ),

                  const SizedBox(height: 35),

                  Wrap(
                    spacing: 12,
                    runSpacing: 12,
                    children: [
                      _featureChip(
                        Icons.auto_graph_rounded,
                        'Academic Progress',
                      ),
                      _featureChip(
                        Icons.smart_toy_rounded,
                        'AI Advisor',
                      ),
                      _featureChip(
                        Icons.menu_book_rounded,
                        'Smart Learning',
                      ),
                    ],
                  ),

                  const Spacer(),

                  const Text(
                    '© UniMate • Your campus, connected.',
                    style: TextStyle(
                      color: Color(0xFF9FB5D8),
                      fontSize: 12,
                    ),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _decorativeCircle(double size, Color color) {
    return Container(
      width: size,
      height: size,
      decoration: BoxDecoration(
        shape: BoxShape.circle,
        color: color,
      ),
    );
  }

  Widget _featureChip(IconData icon, String label) {
    return Container(
      padding: const EdgeInsets.symmetric(
        horizontal: 13,
        vertical: 10,
      ),
      decoration: BoxDecoration(
        color: Colors.white.withValues(alpha: 0.09),
        borderRadius: BorderRadius.circular(30),
        border: Border.all(
          color: Colors.white.withValues(alpha: 0.12),
        ),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, color: Colors.white, size: 16),
          const SizedBox(width: 8),
          Text(
            label,
            style: const TextStyle(
              color: Colors.white,
              fontSize: 12,
              fontWeight: FontWeight.w500,
            ),
          ),
        ],
      ),
    );
  }

  // ==========================================
  // RIGHT LOGIN PANEL
  // ==========================================

  Widget _buildLoginPanel() {
    return Container(
      color: const Color(0xFFF4F7FC),
      child: Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.symmetric(
            horizontal: 28,
            vertical: 36,
          ),
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 455),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                // MOBILE LOGO
                if (MediaQuery.sizeOf(context).width < 850) ...[
                  const Icon(
                    Icons.school_rounded,
                    color: blue,
                    size: 48,
                  ),
                  const SizedBox(height: 10),
                  const Text(
                    'UniMate',
                    textAlign: TextAlign.center,
                    style: TextStyle(
                      color: navy,
                      fontSize: 28,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                  const SizedBox(height: 30),
                ],

                const Text(
                  'Welcome back 👋',
                  textAlign: TextAlign.center,
                  style: TextStyle(
                    fontSize: 32,
                    fontWeight: FontWeight.bold,
                    color: navy,
                  ),
                ),

                const SizedBox(height: 10),

                const Text(
                  'Sign in to continue your academic journey',
                  textAlign: TextAlign.center,
                  style: TextStyle(
                    color: muted,
                    fontSize: 14,
                  ),
                ),

                const SizedBox(height: 35),

                Container(
                  padding: const EdgeInsets.all(32),
                  decoration: BoxDecoration(
                    color: Colors.white,
                    borderRadius: BorderRadius.circular(22),
                    border: Border.all(
                      color: const Color(0xFFE8EDF5),
                    ),
                    boxShadow: [
                      BoxShadow(
                        color: navy.withValues(alpha: 0.05),
                        blurRadius: 35,
                        offset: const Offset(0, 14),
                      ),
                    ],
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      const Text(
                        'Sign in as',
                        style: TextStyle(
                          color: navy,
                          fontSize: 14,
                          fontWeight: FontWeight.bold,
                        ),
                      ),

                      const SizedBox(height: 12),

                      _buildRoleSelector(),

                      const SizedBox(height: 27),

                      const Text(
                        'University ID / Code',
                        style: TextStyle(
                          color: navy,
                          fontSize: 13,
                          fontWeight: FontWeight.w600,
                        ),
                      ),

                      const SizedBox(height: 9),

                      TextField(
                        controller: _codeController,
                        enabled: !_isLoading,
                        textInputAction: TextInputAction.next,
                        decoration: _inputDecoration(
                          hint: 'Enter your university ID',
                          icon: Icons.badge_outlined,
                        ),
                      ),

                      const SizedBox(height: 23),

                      const Text(
                        'Password',
                        style: TextStyle(
                          color: navy,
                          fontSize: 13,
                          fontWeight: FontWeight.w600,
                        ),
                      ),

                      const SizedBox(height: 9),

                      TextField(
                        controller: _passwordController,
                        enabled: !_isLoading,
                        obscureText: !_showPassword,
                        onSubmitted: (_) => _login(),
                        decoration: _inputDecoration(
                          hint: 'Enter your password',
                          icon: Icons.lock_outline_rounded,
                        ).copyWith(
                          suffixIcon: IconButton(
                            tooltip: _showPassword
                                ? 'Hide password'
                                : 'Show password',
                            onPressed: () {
                              setState(() {
                                _showPassword = !_showPassword;
                              });
                            },
                            icon: Icon(
                              _showPassword
                                  ? Icons.visibility_off_outlined
                                  : Icons.visibility_outlined,
                              color: muted,
                              size: 21,
                            ),
                          ),
                        ),
                      ),

                      if (_errorMessage != null) ...[
                        const SizedBox(height: 18),
                        Container(
                          padding: const EdgeInsets.all(12),
                          decoration: BoxDecoration(
                            color: const Color(0xFFFFF1F2),
                            borderRadius: BorderRadius.circular(10),
                          ),
                          child: Row(
                            children: [
                              const Icon(
                                Icons.error_outline_rounded,
                                color: Color(0xFFE11D48),
                                size: 20,
                              ),
                              const SizedBox(width: 9),
                              Expanded(
                                child: Text(
                                  _errorMessage!,
                                  style: const TextStyle(
                                    color: Color(0xFFBE123C),
                                    fontSize: 12,
                                  ),
                                ),
                              ),
                            ],
                          ),
                        ),
                      ],

                      const SizedBox(height: 28),

                      SizedBox(
                        height: 54,
                        child: ElevatedButton(
                          onPressed: _isLoading ? null : _login,
                          style: ElevatedButton.styleFrom(
                            backgroundColor: blue,
                            foregroundColor: Colors.white,
                            disabledBackgroundColor:
                                blue.withValues(alpha: 0.65),
                            elevation: 0,
                            shape: RoundedRectangleBorder(
                              borderRadius: BorderRadius.circular(12),
                            ),
                          ),
                          child: _isLoading
                              ? const SizedBox(
                                  width: 22,
                                  height: 22,
                                  child: CircularProgressIndicator(
                                    strokeWidth: 2.5,
                                    color: Colors.white,
                                  ),
                                )
                              : const Row(
                                  mainAxisAlignment:
                                      MainAxisAlignment.center,
                                  children: [
                                    Text(
                                      'Sign In',
                                      style: TextStyle(
                                        fontSize: 16,
                                        fontWeight: FontWeight.bold,
                                      ),
                                    ),
                                    SizedBox(width: 10),
                                    Icon(
                                      Icons.arrow_forward_rounded,
                                      size: 20,
                                    ),
                                  ],
                                ),
                        ),
                      ),
                    ],
                  ),
                ),

                const SizedBox(height: 24),

                const Text(
                  'Secure access to your university portal',
                  textAlign: TextAlign.center,
                  style: TextStyle(
                    color: muted,
                    fontSize: 12,
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  // ==========================================
  // ROLE SELECTOR
  // ==========================================

  Widget _buildRoleSelector() {
    return Container(
      padding: const EdgeInsets.all(5),
      decoration: BoxDecoration(
        color: const Color(0xFFF1F5FA),
        borderRadius: BorderRadius.circular(12),
      ),
      child: Row(
        children: [
          _roleTab('Student', 'student', Icons.school_outlined),
          _roleTab(
            'Instructor',
            'instructor',
            Icons.co_present_outlined,
          ),
          _roleTab(
            'Admin',
            'admin',
            Icons.admin_panel_settings_outlined,
          ),
        ],
      ),
    );
  }

  Widget _roleTab(String label, String role, IconData icon) {
    final selected = _selectedRole == role;

    return Expanded(
      child: Material(
        color: selected ? Colors.white : Colors.transparent,
        borderRadius: BorderRadius.circular(9),
        child: InkWell(
          borderRadius: BorderRadius.circular(9),
          onTap: _isLoading
              ? null
              : () {
                  setState(() {
                    _selectedRole = role;
                    _errorMessage = null;
                  });
                },
          child: Padding(
            padding: const EdgeInsets.symmetric(
              vertical: 12,
              horizontal: 3,
            ),
            child: Column(
              children: [
                Icon(
                  icon,
                  size: 20,
                  color: selected ? blue : muted,
                ),
                const SizedBox(height: 5),
                Text(
                  label,
                  style: TextStyle(
                    fontSize: 11,
                    fontWeight:
                        selected ? FontWeight.bold : FontWeight.w500,
                    color: selected ? navy : muted,
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  InputDecoration _inputDecoration({
    required String hint,
    required IconData icon,
  }) {
    return InputDecoration(
      hintText: hint,
      hintStyle: const TextStyle(
        color: Color(0xFFA1AABB),
        fontSize: 13,
      ),
      prefixIcon: Icon(
        icon,
        color: const Color(0xFF8594AA),
        size: 21,
      ),
      filled: true,
      fillColor: const Color(0xFFF8FAFD),
      contentPadding: const EdgeInsets.symmetric(
        horizontal: 16,
        vertical: 18,
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(12),
        borderSide: const BorderSide(
          color: Color(0xFFE2E8F0),
        ),
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(12),
        borderSide: const BorderSide(
          color: blue,
          width: 1.8,
        ),
      ),
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(12),
      ),
    );
  }
}
