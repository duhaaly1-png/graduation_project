// lib/views/instructor/instructor_dashboard.dart
import 'package:flutter/material.dart';
import '../../core/widgets/metric_card.dart';
import '../auth/login_view.dart';
import 'attendance_view.dart';

class InstructorDashboard extends StatelessWidget {
  final String instructorId;
  final String accessToken;

  const InstructorDashboard({
    super.key,
    required this.instructorId,
    required this.accessToken,
  });

  @override
  Widget build(BuildContext context) {
    const primaryColor = Color(0xFF1E6091);

    return Scaffold(
      backgroundColor: const Color(0xFFF8FAFC),
      body: SingleChildScrollView(
        child: Column(
          children: [
            // Instructor Header
            Container(
              padding: const EdgeInsets.fromLTRB(20, 50, 20, 24),
              decoration: const BoxDecoration(
                gradient: LinearGradient(
                  colors: [Color(0xFF1E6091), Color(0xFF0284C7)],
                  begin: Alignment.topLeft,
                  end: Alignment.bottomRight,
                ),
                borderRadius: BorderRadius.only(
                  bottomLeft: Radius.circular(24),
                  bottomRight: Radius.circular(24),
                ),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      const Row(
                        children: [
                          Icon(Icons.badge, color: Colors.white, size: 30),
                          SizedBox(width: 10),
                          Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                "UniMate Faculty",
                                style: TextStyle(
                                  color: Colors.white,
                                  fontSize: 20,
                                  fontWeight: FontWeight.bold,
                                ),
                              ),
                              Text(
                                "Computer Science Department",
                                style: TextStyle(color: Colors.white70, fontSize: 12),
                              ),
                            ],
                          ),
                        ],
                      ),
                      IconButton(
                        icon: const Icon(Icons.logout, color: Colors.white),
                        tooltip: "Logout",
                        onPressed: () {
                          Navigator.pushReplacement(
                            context,
                            MaterialPageRoute(builder: (context) => const LoginView()),
                          );
                        },
                      ),
                    ],
                  ),
                  const SizedBox(height: 24),
                  const Text(
                    "Hello, Dr. Ahmed!",
                    style: TextStyle(
                      color: Colors.white,
                      fontSize: 24,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                  const SizedBox(height: 4),
                  const Text(
                    "Here's your class management portal.",
                    style: TextStyle(color: Colors.white70, fontSize: 14),
                  ),
                ],
              ),
            ),

            // Content Body
            Padding(
              padding: const EdgeInsets.all(20.0),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  // Metrics
                  const Row(
                    children: [
                      Expanded(
                        child: MetricCard(
                          title: "Assigned Classes",
                          value: "3",
                          subtitle: "Spring Semester",
                          icon: Icons.class_,
                          iconBgColor: Color(0xFFE8F1FF),
                          iconColor: Color(0xFF1E6091),
                        ),
                      ),
                      SizedBox(width: 16),
                      Expanded(
                        child: MetricCard(
                          title: "Total Students",
                          value: "145",
                          subtitle: "Across all courses",
                          icon: Icons.groups,
                          iconBgColor: Color(0xFFDCFCE7),
                          iconColor: Color(0xFF16A34A),
                        ),
                      ),
                    ],
                  ),

                  const SizedBox(height: 28),
                  const Text(
                    "Class Management",
                    style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
                  ),
                  const SizedBox(height: 12),

                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceAround,
                    children: [
                      _buildActionItem(Icons.upload_file, "Upload Grades", primaryColor),
                      _buildActionItem(
  Icons.fact_check,
  "Attendance",
  primaryColor,
  onTap: () {
    Navigator.push(
      context,
      MaterialPageRoute(
        builder: (context) => AttendanceView(
          instructorId: instructorId,
          accessToken: accessToken,
        ),
      ),
    );
  },
),
                      _buildActionItem(Icons.campaign, "Announce", primaryColor),
                    ],
                  ),

                  const SizedBox(height: 28),
                  const Text(
                    "Active Teaching Courses",
                    style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
                  ),
                  const SizedBox(height: 12),

                  _buildCourseCard("CS401", "Machine Learning", "48 Students", "Mon / Wed - 10:00 AM"),
                  _buildCourseCard("CS201", "Data Structures", "62 Students", "Tue / Thu - 01:00 PM"),
                  _buildCourseCard("CS405", "Mobile Development", "35 Students", "Sun / Tue - 11:30 AM"),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  
static Widget _buildActionItem(
  IconData icon,
  String label,
  Color color, {
  VoidCallback? onTap,
}) {
  return InkWell(
    onTap: onTap,
    borderRadius: BorderRadius.circular(16),
    child: Column(
      children: [
        Container(
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(
            color: color.withValues(alpha: 0.1),
            borderRadius: BorderRadius.circular(16),
          ),
          child: Icon(icon, color: color, size: 28),
        ),
        const SizedBox(height: 8),
        Text(
          label,
          style: const TextStyle(
            fontSize: 12,
            fontWeight: FontWeight.w600,
          ),
        ),
      ],
    ),
  );
}


  static Widget _buildCourseCard(String code, String name, String students, String schedule) {
    return Container(
      margin: const EdgeInsets.only(bottom: 12),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(14),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withValues(alpha: 0.03),
            blurRadius: 8,
            offset: const Offset(0, 2),
          ),
        ],
      ),
      child: Row(
        children: [
          Container(
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              color: const Color(0xFFE8F1FF),
              borderRadius: BorderRadius.circular(12),
            ),
            child: const Icon(Icons.school, color: Color(0xFF1E6091)),
          ),
          const SizedBox(width: 16),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  "$code - $name",
                  style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 15),
                ),
                const SizedBox(height: 4),
                Text(
                  "$students  •  $schedule",
                  style: const TextStyle(color: Colors.grey, fontSize: 12),
                ),
              ],
            ),
          ),
          const Icon(Icons.chevron_right, color: Colors.grey),
        ],
      ),
    );
  }
}