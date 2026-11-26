// lib/views/admin/admin_dashboard.dart
import 'package:flutter/material.dart';
import '../../core/widgets/metric_card.dart';
import '../auth/login_view.dart';

class AdminDashboard extends StatelessWidget {
  const AdminDashboard({super.key});

  @override
  Widget build(BuildContext context) {
    const primaryColor = Color(0xFF1E6091);

    return Scaffold(
      backgroundColor: const Color(0xFFF8FAFC),
      body: SingleChildScrollView(
        child: Column(
          children: [
            // Admin Gradient Header
            Container(
              padding: const EdgeInsets.fromLTRB(20, 50, 20, 24),
              decoration: const BoxDecoration(
                gradient: LinearGradient(
                  colors: [Color(0xFF0F172A), Color(0xFF1E6091)],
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
                          Icon(Icons.admin_panel_settings, color: Colors.white, size: 32),
                          SizedBox(width: 10),
                          Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                "UniMate Admin Portal",
                                style: TextStyle(
                                  color: Colors.white,
                                  fontSize: 20,
                                  fontWeight: FontWeight.bold,
                                ),
                              ),
                              Text(
                                "System Administration",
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
                    "Welcome, System Administrator",
                    style: TextStyle(
                      color: Colors.white,
                      fontSize: 22,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                  const SizedBox(height: 4),
                  const Text(
                    "Overview of university operations and active sessions.",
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
                  // System Metrics Row
                  const Row(
                    children: [
                      Expanded(
                        child: MetricCard(
                          title: "Total Students",
                          value: "2,480",
                          subtitle: "+120 this semester",
                          icon: Icons.people_alt,
                          iconBgColor: Color(0xFFE8F1FF),
                          iconColor: Color(0xFF1E6091),
                        ),
                      ),
                      SizedBox(width: 16),
                      Expanded(
                        child: MetricCard(
                          title: "Instructors",
                          value: "142",
                          subtitle: "Active faculty",
                          icon: Icons.assignment_ind,
                          iconBgColor: Color(0xFFE0F2FE),
                          iconColor: Color(0xFF0284C7),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 16),
                  const Row(
                    children: [
                      Expanded(
                        child: MetricCard(
                          title: "Active Courses",
                          value: "86",
                          subtitle: "Spring Semester",
                          icon: Icons.menu_book_rounded,
                          iconBgColor: Color(0xFFDCFCE7),
                          iconColor: Color(0xFF16A34A),
                        ),
                      ),
                      SizedBox(width: 16),
                      Expanded(
                        child: MetricCard(
                          title: "System Health",
                          value: "99.9%",
                          subtitle: "Optimal performance",
                          icon: Icons.health_and_safety,
                          iconBgColor: Color(0xFFFEF3C7),
                          iconColor: Colors.amber,
                        ),
                      ),
                    ],
                  ),

                  const SizedBox(height: 28),
                  const Text(
                    "Quick Management Actions",
                    style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
                  ),
                  const SizedBox(height: 12),

                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceAround,
                    children: [
                      _buildAdminAction(Icons.person_add_alt_1, "Add User", primaryColor),
                      _buildAdminAction(Icons.add_home_work, "Add Course", primaryColor),
                      _buildAdminAction(Icons.analytics, "System Logs", primaryColor),
                      _buildAdminAction(Icons.settings, "Settings", primaryColor),
                    ],
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  static Widget _buildAdminAction(IconData icon, String label, Color color) {
    return Column(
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
          style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600),
        ),
      ],
    );
  }
}