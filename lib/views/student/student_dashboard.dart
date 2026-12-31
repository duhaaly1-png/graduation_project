import 'course_recommender.dart';
import 'ai_chatbot.dart';

import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../../services/api_service.dart';
import '../auth/login_view.dart';
import 'gpa_simulator.dart';
import 'prerequisite_tree.dart';

class StudentDashboard extends StatefulWidget {
  final String studentId;
  final String accessToken;

  const StudentDashboard({
    super.key,
    required this.studentId,
    required this.accessToken,
  });

  @override
  State<StudentDashboard> createState() => _StudentDashboardState();
}

class _StudentDashboardState extends State<StudentDashboard> {
  static const Color navy = Color(0xFF18191B);
  static const Color blue = Color(0xFF2563EB);
  static const Color background = Color(0xFFF7F7F5);

  String studentName = '';
  bool isLoading = true;
  String? errorMessage;

  String selectedPage = 'Dashboard';

  Map<String, dynamic>? academicSummary;
  bool academicLoading = true;
  String? academicError;
  // Enrolled courses from FastAPI
  List<Map<String, dynamic>> enrolledCourseList = [];
  bool coursesLoading = true;
  String? coursesError;

  // Academic records are read-only; imported scores are not official grades.
  List<Map<String, dynamic>> academicHistory = [];
  bool historyLoading = true;
  String? historyError;

  // Graduation Progress
  Map<String, dynamic>? graduationProgress;
  bool graduationLoading = true;
  String? graduationError;

  @override
  void initState() {
    super.initState();
    loadStudent();
    loadAcademicSummary();
    loadEnrolledCourses();
    loadAcademicHistory();
    loadGraduationProgress();
  }

  // ==========================================
  // LOAD GRADUATION PROGRESS
  // ==========================================

  Future<void> loadGraduationProgress() async {
    setState(() {
      graduationLoading = true;
      graduationError = null;
    });

    try {
      final response = await ApiService.getGraduationProgress(
        studentId: widget.studentId,
        accessToken: widget.accessToken,
      );

      if (!mounted) return;

      setState(() {
        graduationProgress = response;
        graduationLoading = false;
        graduationError = null;
      });
    } catch (error) {
      debugPrint('Error loading graduation progress: $error');

      if (!mounted) return;

      setState(() {
        graduationLoading = false;
        graduationError = 'Unable to load graduation progress';
      });
    }
  }

  Future<void> loadEnrolledCourses() async {
    setState(() {
      coursesLoading = true;
      coursesError = null;
    });

    try {
      final courses = await ApiService.getEnrolledCourses(
        studentId: widget.studentId,
        accessToken: widget.accessToken,
      );

      if (!mounted) return;

      setState(() {
        enrolledCourseList = courses;
        coursesLoading = false;
        coursesError = null;
      });
    } catch (error) {
      debugPrint('Error loading enrolled courses: $error');

      if (!mounted) return;

      setState(() {
        coursesLoading = false;
        coursesError = 'Unable to load enrolled courses';
      });
    }
  }

  Future<void> loadAcademicHistory() async {
    setState(() {
      historyLoading = true;
      historyError = null;
    });

    try {
      // Matches the positional getAcademicHistory(String studentId, String token)
      // method in the ApiService code you shared.
      final response = await ApiService.getAcademicHistory(
        studentId: widget.studentId,
        accessToken: widget.accessToken,
      );

      final records = (response['courses'] as List<dynamic>? ?? [])
          .map((item) => Map<String, dynamic>.from(item as Map))
          .toList();

      if (!mounted) return;
      setState(() {
        academicHistory = records;
        historyLoading = false;
      });
    } catch (error) {
      debugPrint('Error loading academic history: $error');
      if (!mounted) return;
      setState(() {
        historyLoading = false;
        historyError = 'Unable to load academic history';
      });
    }
  }

  Future<void> loadStudent() async {
    try {
      final student = await ApiService.getStudent(
        widget.studentId,
        widget.accessToken,
      );

      if (!mounted) return;

      setState(() {
        studentName = (student['full_name'] ?? '').toString();
        isLoading = false;
        errorMessage = null;
      });
    } catch (error) {
      debugPrint('Error loading student: $error');

      if (!mounted) return;

      setState(() {
        isLoading = false;
        errorMessage = 'Unable to load student information';
      });
    }
  }

  Future<void> loadAcademicSummary() async {
    setState(() {
      academicLoading = true;
      academicError = null;
    });
    try {
      final summary = await ApiService.getAcademicSummary(
        widget.studentId,
        widget.accessToken,
      );
      if (!mounted) return;
      setState(() {
        academicSummary = summary;
        academicLoading = false;
      });
    } catch (error) {
      debugPrint('Error loading academic summary: $error');
      if (!mounted) return;
      setState(() {
        academicLoading = false;
        academicError = 'Unable to load academic summary';
      });
    }
  }

  double? get provisionalGpa {
    final value = academicSummary?['provisional_gpa'];
    return value is num ? value.toDouble() : null;
  }

  int? get enrolledCourses {
    final value = academicSummary?['enrolled_courses'];
    return value is num ? value.toInt() : null;
  }

  int? get enrolledCredits {
    final value = academicSummary?['enrolled_credits'];
    return value is num ? value.toInt() : null;
  }

  String get firstName {
    final name = studentName.trim();

    if (name.isEmpty) {
      return 'Student';
    }

    return name.split(RegExp(r'\s+')).first;
  }

  void openGpaSimulator() {
    Navigator.of(context).push(
      MaterialPageRoute(
        builder: (_) => GpaSimulator(
          studentId: widget.studentId,
          accessToken: widget.accessToken,
        ),
      ),
    );
  }

  void selectPage(String page) {
    if (page == 'Dashboard') {
      setState(() => selectedPage = page);
      return;
    }
    if (page == 'GPA Simulator') {
      openGpaSimulator();
    } else if (page == 'Prerequisite Tree') {
      Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) => PrerequisiteTreePage(
            studentId: widget.studentId,
            accessToken: widget.accessToken,
          ),
        ),
      );
    } else if (page == 'Course Recommender') {
      Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) => Scaffold(
            appBar: AppBar(
              title: const Text('UniMate'),
              backgroundColor: const Color(0xFFF7F8FC),
              foregroundColor: navy,
              elevation: 0,
            ),
            body: CourseRecommender(
              studentId: widget.studentId,
              accessToken: widget.accessToken,
            ),
          ),
        ),
      );
    } else if (page == 'AI Chatbot') {
      Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) => AIChatbot(
            studentId: widget.studentId,
            accessToken: widget.accessToken,
          ),
        ),
      );
    } else if (page == 'Smart Timetable') {
      _showIntegrationPlaceholder(page);
    }
  }

  void _showIntegrationPlaceholder(String feature) {
    final descriptions = <String, String>{
      'Smart Timetable': 'A dedicated timetable area is ready for your team to connect the scheduling feature.',
      'AI Chatbot': 'A dedicated academic assistant area is ready for your team to connect the chatbot.',
    };

    showDialog<void>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(18)),
        title: Text(feature),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Chip(label: Text('Coming soon')),
            const SizedBox(height: 12),
            Text(descriptions[feature] ?? 'Integration is pending.'),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialogContext),
            child: const Text('Close'),
          ),
        ],
      ),
    );
  }

  // ==========================================
  // LOGOUT FUNCTION
  // ==========================================

  Future<void> _logout() async {
    final shouldLogout = await showDialog<bool>(
      context: context,
      builder: (dialogContext) {
        return AlertDialog(
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(18),
          ),
          title: const Row(
            children: [
              Icon(Icons.logout_rounded, color: Color(0xFFE5484D)),
              SizedBox(width: 12),
              Text('Log Out'),
            ],
          ),
          content: const Text('Are you sure you want to log out of UniMate?'),
          actions: [
            TextButton(
              onPressed: () {
                Navigator.pop(dialogContext, false);
              },
              child: const Text('Cancel'),
            ),
            ElevatedButton(
              onPressed: () {
                Navigator.pop(dialogContext, true);
              },
              style: ElevatedButton.styleFrom(
                backgroundColor: const Color(0xFFE5484D),
                foregroundColor: Colors.white,
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(10),
                ),
              ),
              child: const Text('Log Out'),
            ),
          ],
        );
      },
    );

    if (shouldLogout != true || !mounted) return;

    // Remove the authenticated dashboard from navigation history.
    Navigator.of(context).pushAndRemoveUntil(
      MaterialPageRoute(builder: (_) => const LoginView()),
      (route) => false,
    );
  }

  // ==========================================
  // MAIN SCREEN
  // ==========================================

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: background,
      body: LayoutBuilder(
        builder: (context, constraints) {
          final isDesktop = constraints.maxWidth >= 900;

          if (!isDesktop) {
            return Scaffold(
              backgroundColor: background,
              appBar: AppBar(
                title: const Text(
                  'UniMate',
                  style: TextStyle(fontWeight: FontWeight.bold),
                ),
                backgroundColor: Colors.white,
                foregroundColor: navy,
                elevation: 0,
              ),
              drawer: Drawer(child: _buildSidebar()),
              body: _buildMainContent(),
            );
          }

          return Row(
            children: [
              SizedBox(width: 220, child: _buildSidebar()),
              Expanded(child: _buildMainContent()),
            ],
          );
        },
      ),
    );
  }

  // ==========================================
  // SIDEBAR
  // ==========================================

  Widget _buildSidebar() {
    return Container(
      color: navy,
      child: SafeArea(
        child: Column(
          children: [
            // Scrollable navigation.
            Expanded(
              child: SingleChildScrollView(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Padding(
                      padding: const EdgeInsets.fromLTRB(25, 30, 20, 40),
                      child: Row(
                        children: [
                          Container(
                            padding: const EdgeInsets.all(10),
                            decoration: BoxDecoration(
                              color: Colors.white.withValues(alpha: 0.12),
                              borderRadius: BorderRadius.circular(13),
                            ),
                            child: const Icon(
                              Icons.school_rounded,
                              color: Colors.white,
                              size: 29,
                            ),
                          ),
                          const SizedBox(width: 12),
                          const Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                'UniMate',
                                style: TextStyle(
                                  color: Colors.white,
                                  fontSize: 23,
                                  fontWeight: FontWeight.bold,
                                ),
                              ),
                              Text(
                                'STUDENT PORTAL',
                                style: TextStyle(
                                  color: Color(0xFF9AABC5),
                                  fontSize: 10,
                                  letterSpacing: 1.5,
                                ),
                              ),
                            ],
                          ),
                        ],
                      ),
                    ),

                    _sidebarItem(Icons.dashboard_rounded, 'Dashboard'),
                    const Padding(
                      padding: EdgeInsets.fromLTRB(28, 20, 16, 8),
                      child: Text(
                        'ACADEMIC TOOLS',
                        style: TextStyle(
                          color: Color(0xFF9AABC5),
                          fontSize: 10,
                          letterSpacing: 1.4,
                          fontWeight: FontWeight.bold,
                        ),
                      ),
                    ),
                    _sidebarItem(Icons.calculate_rounded, 'GPA Simulator'),
                    _sidebarItem(
                      Icons.account_tree_rounded,
                      'Prerequisite Tree',
                    ),
                    const Padding(
                      padding: EdgeInsets.fromLTRB(28, 20, 16, 8),
                      child: Text(
                        'SMART FEATURES',
                        style: TextStyle(
                          color: Color(0xFF9AABC5),
                          fontSize: 10,
                          letterSpacing: 1.1,
                          fontWeight: FontWeight.bold,
                        ),
                      ),
                    ),
                    _sidebarItem(
                      Icons.calendar_month_rounded,
                      'Smart Timetable',
                    ),
                    _sidebarItem(
                      Icons.auto_awesome_rounded,
                      'Course Recommender',
                    ),
                    _sidebarItem(Icons.smart_toy_outlined, 'AI Chatbot'),

                    const SizedBox(height: 12),
                  ],
                ),
              ),
            ),

            // LOGOUT BUTTON
            Padding(
              padding: const EdgeInsets.fromLTRB(18, 8, 18, 4),
              child: Material(
                color: const Color(0xFF3A2D46),
                borderRadius: BorderRadius.circular(12),
                child: InkWell(
                  borderRadius: BorderRadius.circular(12),
                  onTap: _logout,
                  child: const Padding(
                    padding: EdgeInsets.symmetric(horizontal: 16, vertical: 14),
                    child: Row(
                      children: [
                        Icon(
                          Icons.logout_rounded,
                          color: Color(0xFFFFA4A4),
                          size: 21,
                        ),
                        SizedBox(width: 14),
                        Text(
                          'Log Out',
                          style: TextStyle(
                            color: Color(0xFFFFC1C1),
                            fontSize: 14,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ),

            // STUDENT PROFILE
            Padding(
              padding: const EdgeInsets.all(18),
              child: Container(
                padding: const EdgeInsets.all(14),
                decoration: BoxDecoration(
                  color: Colors.white.withValues(alpha: 0.08),
                  borderRadius: BorderRadius.circular(14),
                ),
                child: Row(
                  children: [
                    const CircleAvatar(
                      backgroundColor: Color(0xFF4D75D9),
                      child: Icon(Icons.person, color: Colors.white),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            studentName.isEmpty ? 'Student' : studentName,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: const TextStyle(
                              color: Colors.white,
                              fontWeight: FontWeight.bold,
                              fontSize: 13,
                            ),
                          ),
                          Text(
                            'ID: ${widget.studentId}',
                            style: const TextStyle(
                              color: Color(0xFFAAB9D0),
                              fontSize: 11,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _sidebarItem(IconData icon, String title) {
    final isSelected = selectedPage == title;

    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 13, vertical: 3),
      child: Material(
        color: isSelected ? const Color(0xFF2C4775) : Colors.transparent,
        borderRadius: BorderRadius.circular(12),
        child: InkWell(
          borderRadius: BorderRadius.circular(12),
          onTap: () => selectPage(title),
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
            child: Row(
              children: [
                Icon(
                  icon,
                  color: isSelected ? Colors.white : const Color(0xFF9DAEC8),
                  size: 21,
                ),
                const SizedBox(width: 15),
                Expanded(
                  child: Text(
                    title,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    softWrap: false,
                    style: TextStyle(
                      color: isSelected
                          ? Colors.white
                          : const Color(0xFFB4C0D4),
                      fontSize: 14,
                      fontWeight: isSelected
                          ? FontWeight.bold
                          : FontWeight.w500,
                    ),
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
  // MAIN CONTENT
  // ==========================================

  Widget _buildMainContent() {
    return SingleChildScrollView(
      padding: const EdgeInsets.symmetric(horizontal: 28, vertical: 24),
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 1420),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              _buildReferenceHeader(),
              const SizedBox(height: 24),
              LayoutBuilder(
                builder: (context, constraints) {
                  if (constraints.maxWidth < 950) {
                    return Column(
                      children: [
                        _buildReferenceLeft(),
                        const SizedBox(height: 20),
                        _buildReferenceRight(),
                      ],
                    );
                  }
                  return Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Expanded(flex: 7, child: _buildReferenceLeft()),
                      const SizedBox(width: 22),
                      Expanded(flex: 3, child: _buildReferenceRight()),
                    ],
                  );
                },
              ),
              const SizedBox(height: 28),
              _buildQuickAccess(),
              const SizedBox(height: 24),
              _buildGpaCard(),
              const SizedBox(height: 24),
              _buildAcademicHistorySection(),
              const SizedBox(height: 24),
              _buildGraduationProgressSection(),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildReferenceHeader() {
    return LayoutBuilder(
      builder: (context, constraints) {
        return Wrap(
          alignment: WrapAlignment.spaceBetween,
          crossAxisAlignment: WrapCrossAlignment.center,
          spacing: 18,
          runSpacing: 12,
          children: [
            Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Hello, $firstName 👋',
                  style: const TextStyle(
                    color: navy,
                    fontSize: 27,
                    fontWeight: FontWeight.w800,
                  ),
                ),
                const SizedBox(height: 5),
                Text(
                  'Your UniMate academic workspace · ${widget.studentId}',
                  style: const TextStyle(
                    fontSize: 12,
                    color: Color(0xFF7D828C),
                  ),
                ),
              ],
            ),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(12),
                border: Border.all(color: const Color(0xFFE9E9EA)),
              ),
              child: const Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(
                    Icons.school_outlined,
                    size: 18,
                    color: Color(0xFF555A63),
                  ),
                  SizedBox(width: 8),
                  Text(
                    'Student Portal',
                    style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600),
                  ),
                ],
              ),
            ),
          ],
        );
      },
    );
  }

  Widget _buildReferenceLeft() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        LayoutBuilder(
          builder: (context, constraints) {
            final columns = constraints.maxWidth >= 500 ? 3 : 1;
            final width = (constraints.maxWidth - (columns - 1) * 12) / columns;
            return Wrap(
              spacing: 12,
              runSpacing: 12,
              children: [
                _pastelMetric(
                  width,
                  'ESTIMATED GPA',
                  academicLoading
                      ? '...'
                      : provisionalGpa?.toStringAsFixed(2) ?? 'N/A',
                  'Unverified / 4.00',
                  Icons.speed_rounded,
                  const Color(0xFFE9E4FA),
                ),
                _pastelMetric(
                  width,
                  'ENROLLED COURSES',
                  academicLoading
                      ? '...'
                      : enrolledCourses?.toString() ?? 'N/A',
                  'Current enrollment',
                  Icons.menu_book_outlined,
                  const Color(0xFFE2F1FA),
                ),
                _pastelMetric(
                  width,
                  'ENROLLED CREDITS',
                  academicLoading
                      ? '...'
                      : enrolledCredits?.toString() ?? 'N/A',
                  'Current enrollment',
                  Icons.school_outlined,
                  const Color(0xFFE4F0E8),
                ),
              ],
            );
          },
        ),
        const SizedBox(height: 26),
        Row(
          children: [
            const Expanded(
              child: Text(
                'My Schedule',
                style: TextStyle(
                  fontSize: 20,
                  fontWeight: FontWeight.w800,
                  color: navy,
                ),
              ),
            ),
            TextButton.icon(
              onPressed: () => selectPage('Smart Timetable'),
              icon: const Icon(Icons.open_in_new, size: 15),
              label: const Text('Smart Timetable'),
            ),
          ],
        ),
        const SizedBox(height: 10),
        _buildSchedulePlaceholder(),
      ],
    );
  }

  Widget _pastelMetric(
    double width,
    String title,
    String value,
    String subtitle,
    IconData icon,
    Color color,
  ) {
    return Container(
      width: width,
      height: 162,
      padding: const EdgeInsets.all(17),
      decoration: BoxDecoration(
        color: color,
        borderRadius: BorderRadius.circular(16),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, size: 23, color: navy),
          const Spacer(),
          Text(
            title,
            style: const TextStyle(
              fontSize: 10,
              fontWeight: FontWeight.w800,
              letterSpacing: 0.6,
              color: navy,
            ),
          ),
          const SizedBox(height: 7),
          Text(
            value,
            style: const TextStyle(
              fontSize: 29,
              fontWeight: FontWeight.w900,
              color: navy,
            ),
          ),
          Text(
            subtitle,
            style: const TextStyle(fontSize: 10, color: Color(0xFF5F6672)),
          ),
        ],
      ),
    );
  }

  Widget _buildSchedulePlaceholder() {
    const days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
    return Container(
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: const Color(0xFFE9E9EA)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Row(
            children: [
              Icon(Icons.calendar_month_outlined, color: navy, size: 19),
              SizedBox(width: 8),
              Expanded(
                child: Text(
                  'Weekly timetable',
                  style: TextStyle(fontSize: 14, fontWeight: FontWeight.w700),
                ),
              ),
              Text(
                'Awaiting integration',
                style: TextStyle(fontSize: 10, color: Color(0xFF777D87)),
              ),
            ],
          ),
          const SizedBox(height: 18),
          SizedBox(
            height: 285,
            child: Row(
              children: [
                SizedBox(
                  width: 40,
                  child: Column(
                    children: [
                      const SizedBox(height: 35),
                      for (final hour in ['8 AM', '10 AM', '12 PM', '2 PM'])
                        Expanded(
                          child: Align(
                            alignment: Alignment.topLeft,
                            child: Text(
                              hour,
                              style: const TextStyle(
                                fontSize: 9,
                                color: Color(0xFF8D9199),
                              ),
                            ),
                          ),
                        ),
                    ],
                  ),
                ),
                Expanded(
                  child: Row(
                    children: [
                      for (var i = 0; i < days.length; i++)
                        Expanded(
                          child: Column(
                            children: [
                              Container(
                                height: 34,
                                alignment: Alignment.center,
                                decoration: BoxDecoration(
                                  color: i == 4
                                      ? const Color(0xFF202124)
                                      : Colors.transparent,
                                  borderRadius: BorderRadius.circular(7),
                                ),
                                child: Text(
                                  days[i],
                                  style: TextStyle(
                                    fontSize: 10,
                                    fontWeight: FontWeight.w600,
                                    color: i == 4 ? Colors.white : navy,
                                  ),
                                ),
                              ),
                              Expanded(
                                child: Container(
                                  decoration: BoxDecoration(
                                    border: Border(
                                      left: BorderSide(
                                        color: const Color(0xFFEDEEF0),
                                        width: i == 0 ? 0 : 1,
                                      ),
                                    ),
                                  ),
                                  child: Column(
                                    children: [
                                      for (var j = 0; j < 4; j++)
                                        Expanded(
                                          child: Container(
                                            decoration: const BoxDecoration(
                                              border: Border(
                                                bottom: BorderSide(
                                                  color: Color(0xFFF0F1F3),
                                                ),
                                              ),
                                            ),
                                          ),
                                        ),
                                    ],
                                  ),
                                ),
                              ),
                            ],
                          ),
                        ),
                    ],
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 10),
          const Text(
            'Class times will appear when the Smart Timetable is connected. No schedule has been assumed.',
            style: TextStyle(fontSize: 11, color: Color(0xFF777D87)),
          ),
        ],
      ),
    );
  }

  Widget _buildReferenceRight() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            const Expanded(
              child: Text(
                'My Courses',
                style: TextStyle(
                  fontSize: 19,
                  fontWeight: FontWeight.w800,
                  color: navy,
                ),
              ),
            ),
            Text(
              '${enrolledCourseList.length} enrolled',
              style: const TextStyle(fontSize: 11, color: Color(0xFF777D87)),
            ),
          ],
        ),
        const SizedBox(height: 12),
        if (coursesLoading)
          const Center(child: CircularProgressIndicator())
        else if (coursesError != null)
          TextButton(
            onPressed: loadEnrolledCourses,
            child: const Text('Retry loading courses'),
          )
        else if (enrolledCourseList.isEmpty)
          const Text('No enrolled courses available')
        else
          for (var i = 0; i < enrolledCourseList.length; i++)
            _compactCourse(enrolledCourseList[i], i),
        const SizedBox(height: 22),
        const Text(
          'Smart Features',
          style: TextStyle(
            fontSize: 19,
            fontWeight: FontWeight.w800,
            color: navy,
          ),
        ),
        const SizedBox(height: 12),
        _featureShortcut(
          'Smart Timetable',
          Icons.calendar_today_outlined,
          const Color(0xFFF7E8DE),
        ),
        _featureShortcut(
          'Course Recommender',
          Icons.auto_awesome_outlined,
          const Color(0xFFE9E5FA),
        ),
        _featureShortcut(
          'AI Chatbot',
          Icons.chat_bubble_outline,
          const Color(0xFFE3F0F7),
        ),
      ],
    );
  }

  Widget _compactCourse(Map<String, dynamic> course, int index) {
    const colors = [
      Color(0xFFE6E7FB),
      Color(0xFFE1F1F5),
      Color(0xFFE9F2E5),
      Color(0xFFF9EADF),
    ];
    final name = (course['course_name'] ?? 'Unnamed course').toString();
    final code = (course['course_id'] ?? '').toString();
    final credits = (course['credit_hours'] ?? 0).toString();
    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.all(13),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: const Color(0xFFE9E9EA)),
      ),
      child: Row(
        children: [
          Container(
            width: 48,
            height: 48,
            alignment: Alignment.center,
            decoration: BoxDecoration(
              color: colors[index % colors.length],
              borderRadius: BorderRadius.circular(11),
            ),
            child: const Icon(Icons.menu_book_outlined, size: 22, color: navy),
          ),
          const SizedBox(width: 11),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  name,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w700,
                    color: navy,
                  ),
                ),
                const SizedBox(height: 5),
                Text(
                  '$code · $credits CH',
                  style: const TextStyle(
                    fontSize: 10,
                    color: Color(0xFF7C8189),
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _featureShortcut(String title, IconData icon, Color color) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 9),
      child: Material(
        color: Colors.white,
        borderRadius: BorderRadius.circular(13),
        child: InkWell(
          borderRadius: BorderRadius.circular(13),
          onTap: () => selectPage(title),
          child: Container(
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(13),
              border: Border.all(color: const Color(0xFFE9E9EA)),
            ),
            child: Row(
              children: [
                Container(
                  width: 37,
                  height: 37,
                  decoration: BoxDecoration(
                    color: color,
                    borderRadius: BorderRadius.circular(10),
                  ),
                  child: Icon(icon, size: 19, color: navy),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: Text(
                    title,
                    style: const TextStyle(
                      fontSize: 12,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ),
                Text(
                  title == 'Course Recommender' ? 'Ready' : 'Soon',
                  style: TextStyle(
                    fontSize: 10,
                    color: title == 'Course Recommender'
                        ? const Color(0xFF378568)
                        : const Color(0xFF888D95),
                  ),
                ),
                const SizedBox(width: 5),
                const Icon(Icons.chevron_right, size: 17),
              ],
            ),
          ),
        ),
      ),
    );
  }

  // ==========================================
  // TOP BAR
  // ==========================================

  Widget _buildTopBar() {
    return Row(
      children: [
        const Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                'Student Dashboard',
                style: TextStyle(
                  fontSize: 24,
                  fontWeight: FontWeight.bold,
                  color: navy,
                ),
              ),
              SizedBox(height: 5),
              Text(
                'Your academic journey at a glance',
                style: TextStyle(color: Colors.grey, fontSize: 13),
              ),
            ],
          ),
        ),

        const CircleAvatar(
          radius: 21,
          backgroundColor: Color(0xFFDCE8FF),
          child: Icon(Icons.person, color: blue),
        ),

        const SizedBox(width: 10),

        Flexible(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                studentName.isEmpty ? 'Student' : studentName,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(
                  fontWeight: FontWeight.bold,
                  color: navy,
                  fontSize: 13,
                ),
              ),
              Text(
                widget.studentId,
                style: const TextStyle(color: Colors.grey, fontSize: 11),
              ),
            ],
          ),
        ),
      ],
    );
  }

  // ==========================================
  // WELCOME SECTION
  // ==========================================

  Widget _buildWelcomeSection() {
    return LayoutBuilder(
      builder: (context, constraints) {
        final greeting = Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              isLoading
                  ? 'Loading student...'
                  : errorMessage != null
                  ? errorMessage!
                  : 'Hello, $firstName! 👋',
              style: const TextStyle(
                color: navy,
                fontSize: 30,
                fontWeight: FontWeight.bold,
              ),
            ),
            const SizedBox(height: 6),
            const Text(
              'Keep up the great work! Your future looks bright.',
              style: TextStyle(fontSize: 15, color: Color(0xFF8490A4)),
            ),
          ],
        );

        final semesterLabel = Container(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
          decoration: BoxDecoration(
            color: Colors.white,
            borderRadius: BorderRadius.circular(12),
            border: Border.all(color: const Color(0xFFE4EAF3)),
          ),
          child: const Text('Academic overview'),
        );

        if (constraints.maxWidth < 650) {
          return Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [greeting, const SizedBox(height: 18), semesterLabel],
          );
        }

        return Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Flexible(child: greeting),
            const SizedBox(width: 20),
            semesterLabel,
          ],
        );
      },
    );
  }

  // ==========================================
  // ANNOUNCEMENT
  // ==========================================

  // ==========================================
  // GPA CARD
  // ==========================================

  Widget _buildGpaCard() {
    return _whiteCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Row(
            children: [
              Icon(Icons.bar_chart_rounded, color: blue, size: 26),
              SizedBox(width: 10),
              Expanded(
                child: Text(
                  'Academic Summary',
                  style: TextStyle(
                    fontSize: 19,
                    fontWeight: FontWeight.bold,
                    color: navy,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 20),
          if (academicLoading)
            const Center(
              child: Padding(
                padding: EdgeInsets.all(24),
                child: CircularProgressIndicator(),
              ),
            )
          else if (academicError != null)
            Column(
              children: [
                Text(academicError!, style: const TextStyle(color: Colors.red)),
                TextButton(
                  onPressed: loadAcademicSummary,
                  child: const Text('Retry'),
                ),
              ],
            )
          else
            LayoutBuilder(
              builder: (context, constraints) {
                final gpa = provisionalGpa;
                final gauge = SizedBox(
                  height: 230,
                  child: Center(
                    child: SizedBox(
                      width: 360,
                      height: 230,
                      child: CustomPaint(
                        painter: _GpaGaugePainter(value: gpa ?? 0),
                        child: Column(
                          mainAxisAlignment: MainAxisAlignment.end,
                          children: [
                            Text(
                              gpa?.toStringAsFixed(2) ?? 'N/A',
                              style: const TextStyle(
                                fontSize: 44,
                                fontWeight: FontWeight.bold,
                                color: navy,
                              ),
                            ),
                            const Text(
                              'Unverified GPA Estimate / 4.00',
                              style: TextStyle(
                                color: Colors.grey,
                                fontSize: 14,
                              ),
                            ),
                            const SizedBox(height: 8),
                            const Text(
                              'Not an official finalized GPA',
                              style: TextStyle(
                                color: Color(0xFF6B7B80),
                                fontSize: 12,
                              ),
                            ),
                            const SizedBox(height: 5),
                          ],
                        ),
                      ),
                    ),
                  ),
                );
                final details = Container(
                  padding: const EdgeInsets.all(24),
                  decoration: BoxDecoration(
                    color: const Color(0xFFECFAF4),
                    borderRadius: BorderRadius.circular(16),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      _summaryLine(
                        'Enrolled courses',
                        enrolledCourses?.toString() ?? 'N/A',
                      ),
                      const SizedBox(height: 14),
                      _summaryLine(
                        'Enrolled credits',
                        enrolledCredits?.toString() ?? 'N/A',
                      ),
                      const SizedBox(height: 14),
                      _summaryLine(
                        'Official GPA',
                        academicSummary?['cumulative_gpa']?.toString() ??
                            'Not available',
                      ),
                    ],
                  ),
                );
                if (constraints.maxWidth < 650) {
                  return Column(
                    children: [
                      gauge,
                      const SizedBox(height: 18),
                      SizedBox(width: double.infinity, child: details),
                    ],
                  );
                }
                return Row(
                  children: [
                    Expanded(flex: 3, child: gauge),
                    const SizedBox(width: 24),
                    Expanded(flex: 2, child: details),
                  ],
                );
              },
            ),
        ],
      ),
    );
  }

  Widget _summaryLine(String label, String value) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          label,
          style: const TextStyle(color: Color(0xFF6B7B80), fontSize: 12),
        ),
        const SizedBox(height: 4),
        Text(
          value,
          style: const TextStyle(
            color: navy,
            fontWeight: FontWeight.bold,
            fontSize: 18,
          ),
        ),
      ],
    );
  }

  // ==========================================
  // QUICK ACCESS
  // ==========================================

  Widget _buildQuickAccess() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text(
          'Academic Tools & Smart Features',
          style: TextStyle(
            fontSize: 21,
            fontWeight: FontWeight.bold,
            color: navy,
          ),
        ),
        const SizedBox(height: 6),
        const Text(
          'Access your academic tools and upcoming team integrations.',
          style: TextStyle(fontSize: 13, color: Color(0xFF66758C)),
        ),
        const SizedBox(height: 16),
        LayoutBuilder(
          builder: (context, constraints) {
            const gap = 16.0;
            final columns = constraints.maxWidth >= 900
                ? 3
                : constraints.maxWidth >= 520
                ? 2
                : 1;
            final cardWidth =
                (constraints.maxWidth - gap * (columns - 1)) / columns;
            return Wrap(
              spacing: gap,
              runSpacing: gap,
              children: [
                _quickCard(
                  width: cardWidth,
                  title: 'GPA Simulator',
                  subtitle: 'Explore possible GPA scenarios',
                  icon: Icons.calculate_rounded,
                  color: const Color(0xFF2563EB),
                ),
                _quickCard(
                  width: cardWidth,
                  title: 'Prerequisite Tree',
                  subtitle: 'Explore course dependencies',
                  icon: Icons.account_tree_rounded,
                  color: const Color(0xFF159D7B),
                ),
                _quickCard(
                  width: cardWidth,
                  title: 'Smart Timetable',
                  subtitle: 'Plan and view your class schedule',
                  icon: Icons.calendar_month_rounded,
                  color: const Color(0xFF8054D8),
                  comingSoon: true,
                ),
                _quickCard(
                  width: cardWidth,
                  title: 'Course Recommender',
                  subtitle: 'Explore personalized course recommendations',
                  icon: Icons.auto_awesome_rounded,
                  color: const Color(0xFF8054D8),
                  comingSoon: false,
                ),
                _quickCard(
                  width: cardWidth,
                  title: 'AI Chatbot',
                  subtitle: 'Academic assistant integration',
                  icon: Icons.smart_toy_outlined,
                  color: const Color(0xFF8054D8),
                  comingSoon: true,
                ),
              ],
            );
          },
        ),
      ],
    );
  }

  Widget _quickCard({
    required double width,
    required String title,
    required String subtitle,
    required IconData icon,
    required Color color,
    bool comingSoon = false,
  }) {
    return SizedBox(
      width: width,
      child: Material(
        color: Colors.white,
        borderRadius: BorderRadius.circular(18),
        child: InkWell(
          borderRadius: BorderRadius.circular(18),
          onTap: () => selectPage(title),
          child: Container(
            constraints: const BoxConstraints(minHeight: 160),
            padding: const EdgeInsets.all(20),
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(18),
              border: Border.all(color: const Color(0xFFE4EAF3)),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Container(
                      padding: const EdgeInsets.all(10),
                      decoration: BoxDecoration(
                        color: color.withValues(alpha: 0.10),
                        borderRadius: BorderRadius.circular(12),
                      ),
                      child: Icon(icon, color: color, size: 24),
                    ),
                    const Spacer(),
                    if (comingSoon)
                      Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 9,
                          vertical: 5,
                        ),
                        decoration: BoxDecoration(
                          color: const Color(0xFFF0F3F9),
                          borderRadius: BorderRadius.circular(20),
                        ),
                        child: const Text(
                          'Coming soon',
                          style: TextStyle(
                            fontSize: 10,
                            fontWeight: FontWeight.w600,
                            color: Color(0xFF66758C),
                          ),
                        ),
                      )
                    else
                      const Icon(
                        Icons.arrow_outward_rounded,
                        size: 19,
                        color: Color(0xFF66758C),
                      ),
                  ],
                ),
                const SizedBox(height: 20),
                Text(
                  title,
                  style: const TextStyle(
                    fontSize: 16,
                    fontWeight: FontWeight.bold,
                    color: navy,
                  ),
                ),
                const SizedBox(height: 6),
                Text(
                  subtitle,
                  style: const TextStyle(
                    fontSize: 12,
                    height: 1.4,
                    color: Color(0xFF66758C),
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
  // COURSES SECTION
  // ==========================================

  Widget _buildCoursesSection() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text(
          'My Courses',
          style: TextStyle(
            fontSize: 21,
            fontWeight: FontWeight.bold,
            color: navy,
          ),
        ),
        const SizedBox(height: 15),

        _whiteCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              if (coursesLoading)
                const Center(
                  child: Padding(
                    padding: EdgeInsets.all(24),
                    child: CircularProgressIndicator(),
                  ),
                )
              else if (coursesError != null)
                Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      coursesError!,
                      style: const TextStyle(color: Colors.red),
                    ),
                    TextButton(
                      onPressed: loadEnrolledCourses,
                      child: const Text('Retry'),
                    ),
                  ],
                )
              else if (enrolledCourseList.isEmpty)
                const Text('No enrolled courses found.')
              else ...[
                Text(
                  '${enrolledCourseList.length} enrolled courses',
                  style: const TextStyle(
                    fontSize: 17,
                    fontWeight: FontWeight.bold,
                    color: navy,
                  ),
                ),
                const SizedBox(height: 16),

                ...enrolledCourseList.map((course) {
                  final courseId = (course['course_id'] ?? '').toString();
                  final courseName = (course['course_name'] ?? '').toString();
                  final creditHours = (course['credit_hours'] ?? 0).toString();

                  return Padding(
                    padding: const EdgeInsets.only(bottom: 12),
                    child: Container(
                      padding: const EdgeInsets.all(16),
                      decoration: BoxDecoration(
                        color: const Color(0xFFF4F7FC),
                        borderRadius: BorderRadius.circular(12),
                        border: Border.all(color: const Color(0xFFE4EAF3)),
                      ),
                      child: Row(
                        children: [
                          const Icon(
                            Icons.menu_book_rounded,
                            color: blue,
                            size: 24,
                          ),
                          const SizedBox(width: 14),

                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  courseName,
                                  style: const TextStyle(
                                    fontWeight: FontWeight.bold,
                                    fontSize: 15,
                                    color: navy,
                                  ),
                                ),
                                const SizedBox(height: 5),
                                Text(
                                  'Course Code: $courseId',
                                  style: const TextStyle(
                                    color: Colors.grey,
                                    fontSize: 12,
                                  ),
                                ),
                              ],
                            ),
                          ),

                          const SizedBox(width: 8),

                          Text(
                            '$creditHours CH',
                            style: const TextStyle(
                              color: blue,
                              fontWeight: FontWeight.bold,
                              fontSize: 13,
                            ),
                          ),
                        ],
                      ),
                    ),
                  );
                }),
              ],
            ],
          ),
        ),
      ],
    );
  }

  // ==========================================
  // AI ADVISOR
  // ==========================================

  // ==========================================
  // WHITE CARD HELPER
  // ==========================================

  // ==========================================
  // ACADEMIC HISTORY
  // ==========================================

  Widget _buildAcademicHistorySection() {
    final grouped = <String, List<Map<String, dynamic>>>{};
    for (final course in academicHistory) {
      final year = (course['academic_year'] ?? 'Unknown year').toString();
      final semester = (course['semester'] ?? 'Unknown').toString();
      final heading = '$year - Semester $semester';
      grouped.putIfAbsent(heading, () => []).add(course);
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text(
          'Academic History',
          style: TextStyle(
            fontSize: 21,
            fontWeight: FontWeight.bold,
            color: navy,
          ),
        ),
        const SizedBox(height: 15),
        _whiteCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              if (historyLoading)
                const Center(
                  child: Padding(
                    padding: EdgeInsets.all(24),
                    child: CircularProgressIndicator(),
                  ),
                )
              else if (historyError != null)
                Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      historyError!,
                      style: const TextStyle(color: Colors.red),
                    ),
                    TextButton(
                      onPressed: loadAcademicHistory,
                      child: const Text('Retry'),
                    ),
                  ],
                )
              else if (academicHistory.isEmpty)
                const Text('No academic records available.')
              else ...[
                const Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Icon(
                      Icons.info_outline,
                      color: Color(0xFF9A6700),
                      size: 19,
                    ),
                    SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        'Recorded scores are unverified, not official final grades. '
                        'Enrolled courses are not counted as completed.',
                        style: TextStyle(
                          color: Color(0xFF9A6700),
                          fontSize: 13,
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 20),
                for (final entry in grouped.entries) ...[
                  Text(
                    entry.key,
                    style: const TextStyle(
                      fontSize: 17,
                      fontWeight: FontWeight.bold,
                      color: navy,
                    ),
                  ),
                  const SizedBox(height: 12),
                  for (final course in entry.value)
                    _buildHistoryCourseCard(course),
                  const SizedBox(height: 12),
                ],
              ],
            ],
          ),
        ),
      ],
    );
  }

  Widget _buildHistoryCourseCard(Map<String, dynamic> course) {
    final rawGrades = course['grades'];
    final grades = rawGrades is Map
        ? Map<String, dynamic>.from(rawGrades)
        : <String, dynamic>{};
    final score = grades['recorded_total_score'];
    final status = (course['status'] ?? 'Unknown').toString();
    final courseName = (course['course_name'] ?? 'Unnamed course').toString();
    final courseId = (course['course_id'] ?? 'N/A').toString();
    final credits = (course['credit_hours'] ?? 'N/A').toString();

    final details = Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          courseName,
          style: const TextStyle(
            fontWeight: FontWeight.bold,
            fontSize: 15,
            color: navy,
          ),
        ),
        const SizedBox(height: 5),
        Text(
          '$courseId • $credits CH',
          style: const TextStyle(color: Colors.grey, fontSize: 12),
        ),
        const SizedBox(height: 5),
        Text(
          'Status: $status',
          style: const TextStyle(color: Color(0xFF66758C), fontSize: 12),
        ),
      ],
    );

    final scoreLabel = Text(
      score == null ? 'No recorded score' : 'Unverified score: $score',
      style: const TextStyle(
        color: Color(0xFF9A6700),
        fontWeight: FontWeight.w600,
        fontSize: 12,
      ),
    );

    return Container(
      width: double.infinity,
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: const Color(0xFFF4F7FC),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: const Color(0xFFE4EAF3)),
      ),
      child: LayoutBuilder(
        builder: (context, constraints) {
          if (constraints.maxWidth < 450) {
            return Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [details, const SizedBox(height: 10), scoreLabel],
            );
          }
          return Row(
            children: [
              Expanded(child: details),
              const SizedBox(width: 12),
              scoreLabel,
            ],
          );
        },
      ),
    );
  }

  // ==========================================
  // GRADUATION PROGRESS SECTION
  // ==========================================

  Widget _buildGraduationProgressSection() {
    final data = graduationProgress;

    String creditLabel(dynamic value) {
      if (value == null) return 'Not available';

      if (value is num) {
        final formatted = value.toDouble() == value.toInt()
            ? value.toInt().toString()
            : value.toString();

        return '$formatted CH';
      }

      return 'Not available';
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text(
          'Graduation Progress',
          style: TextStyle(
            fontSize: 21,
            fontWeight: FontWeight.bold,
            color: navy,
          ),
        ),
        const SizedBox(height: 15),
        _whiteCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              if (graduationLoading)
                const Center(
                  child: Padding(
                    padding: EdgeInsets.all(24),
                    child: CircularProgressIndicator(),
                  ),
                )
              else if (graduationError != null)
                Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      graduationError!,
                      style: const TextStyle(color: Colors.red),
                    ),
                    TextButton(
                      onPressed: loadGraduationProgress,
                      child: const Text('Retry'),
                    ),
                  ],
                )
              else if (data == null)
                const Text('Graduation information is unavailable.')
              else ...[
                const Row(
                  children: [
                    Icon(Icons.school_rounded, color: blue, size: 25),
                    SizedBox(width: 10),
                    Expanded(
                      child: Text(
                        'Curriculum Requirements',
                        style: TextStyle(
                          fontSize: 18,
                          fontWeight: FontWeight.bold,
                          color: navy,
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 18),
                Text(
                  (data['program'] ?? 'Unknown program').toString(),
                  style: const TextStyle(
                    fontSize: 16,
                    fontWeight: FontWeight.w600,
                    color: navy,
                  ),
                ),
                const SizedBox(height: 22),
                LayoutBuilder(
                  builder: (context, constraints) {
                    final items = [
                      (
                        'Required core credits',
                        creditLabel(data['required_core_credits']),
                      ),
                      (
                        'Currently enrolled credits',
                        creditLabel(data['enrolled_credits']),
                      ),
                      (
                        'Verified completed credits',
                        creditLabel(data['verified_completed_credits']),
                      ),
                      (
                        'Graduation percentage',
                        data['graduation_percentage'] == null
                            ? 'Pending verification'
                            : '${data['graduation_percentage']}%',
                      ),
                    ];

                    final itemWidth = constraints.maxWidth >= 600
                        ? (constraints.maxWidth - 16) / 2
                        : constraints.maxWidth;

                    return Wrap(
                      spacing: 16,
                      runSpacing: 16,
                      children: [
                        for (final item in items)
                          SizedBox(
                            width: itemWidth,
                            child: Container(
                              padding: const EdgeInsets.all(18),
                              decoration: BoxDecoration(
                                color: const Color(0xFFF4F7FC),
                                borderRadius: BorderRadius.circular(14),
                                border: Border.all(
                                  color: const Color(0xFFE4EAF3),
                                ),
                              ),
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    item.$1,
                                    style: const TextStyle(
                                      color: Color(0xFF66758C),
                                      fontSize: 12,
                                    ),
                                  ),
                                  const SizedBox(height: 8),
                                  Text(
                                    item.$2,
                                    style: const TextStyle(
                                      color: navy,
                                      fontSize: 18,
                                      fontWeight: FontWeight.bold,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ),
                      ],
                    );
                  },
                ),
                const SizedBox(height: 20),
                const Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Icon(
                      Icons.info_outline_rounded,
                      color: Color(0xFF9A6700),
                      size: 20,
                    ),
                    SizedBox(width: 10),
                    Expanded(
                      child: Text(
                        'Graduation completion is pending verification. '
                        'Enrolled courses are not completed courses. '
                        'The total graduation requirement and required '
                        'elective credits have not yet been confirmed.',
                        style: TextStyle(
                          color: Color(0xFF9A6700),
                          fontSize: 13,
                          height: 1.5,
                        ),
                      ),
                    ),
                  ],
                ),
              ],
            ],
          ),
        ),
      ],
    );
  }

  Widget _whiteCard({
    required Widget child,
    EdgeInsetsGeometry padding = const EdgeInsets.all(24),
  }) {
    return Container(
      width: double.infinity,
      padding: padding,
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: const Color(0xFFEDF0F6)),
        boxShadow: [
          BoxShadow(
            color: const Color(0xFF172A46).withValues(alpha: 0.035),
            blurRadius: 22,
            offset: const Offset(0, 7),
          ),
        ],
      ),
      child: child,
    );
  }
}

// ==========================================
// GPA GAUGE
// ==========================================

class _GpaGaugePainter extends CustomPainter {
  final double value;

  _GpaGaugePainter({required this.value});

  @override
  void paint(Canvas canvas, Size size) {
    final center = Offset(size.width / 2, size.height * 0.85);

    final radius = math.min(size.width * 0.42, size.height * 0.67);

    final rect = Rect.fromCircle(center: center, radius: radius);

    const strokeWidth = 23.0;

    final backgroundPaint = Paint()
      ..color = const Color(0xFFE9EDF4)
      ..style = PaintingStyle.stroke
      ..strokeWidth = strokeWidth
      ..strokeCap = StrokeCap.round;

    canvas.drawArc(rect, math.pi, math.pi, false, backgroundPaint);

    final gradient = const SweepGradient(
      startAngle: math.pi,
      endAngle: math.pi * 2,
      colors: [
        Color(0xFFEF4444),
        Color(0xFFF97316),
        Color(0xFFFACC15),
        Color(0xFF22C55E),
        Color(0xFF0D9488),
      ],
    );

    final progressPaint = Paint()
      ..shader = gradient.createShader(rect)
      ..style = PaintingStyle.stroke
      ..strokeWidth = strokeWidth
      ..strokeCap = StrokeCap.round;

    final progress = (value / 4.0).clamp(0.0, 1.0);

    canvas.drawArc(rect, math.pi, math.pi * progress, false, progressPaint);
  }

  @override
  bool shouldRepaint(covariant _GpaGaugePainter oldDelegate) {
    return oldDelegate.value != value;
  }
}
