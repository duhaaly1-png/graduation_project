import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../../services/api_service.dart';

class AcademicAnalytics extends StatefulWidget {
  final String studentId;
  final String accessToken;

  const AcademicAnalytics({
    super.key,
    required this.studentId,
    required this.accessToken,
  });

  @override
  State<AcademicAnalytics> createState() => _AcademicAnalyticsState();
}

class _AcademicAnalyticsState extends State<AcademicAnalytics> {
  static const Color navy = Color(0xFF18191B);
  static const Color blue = Color(0xFF2563EB);
  static const Color green = Color(0xFF25865A);
  static const Color background = Color(0xFFF7F7F5);

  static const List<Color> chartColors = [
    Color(0xFF25865A),
    Color(0xFF67AB8B),
    Color(0xFF4169E1),
    Color(0xFF7894DF),
    Color(0xFF98A8D8),
    Color(0xFFADA0D9),
    Color(0xFFCFB2DF),
    Color(0xFFE5BE86),
    Color(0xFFDAA369),
    Color(0xFFD48B69),
    Color(0xFFCC6666),
  ];

  Map<String, dynamic>? analyticsData;

  bool loading = true;
  String? errorMessage;

  @override
  void initState() {
    super.initState();
    loadAnalytics();
  }

  // ==========================================================
  // RESPONSE HELPERS
  // ==========================================================

  Map<String, dynamic> asMap(dynamic value) {
    if (value is Map) {
      return Map<String, dynamic>.from(value);
    }

    return {};
  }

  List<Map<String, dynamic>> asMaps(dynamic value) {
    if (value is List) {
      return value
          .whereType<Map>()
          .map((item) => Map<String, dynamic>.from(item))
          .toList();
    }

    return [];
  }

  String display(dynamic value) {
    return value?.toString() ?? 'N/A';
  }

  String number(dynamic value, {int decimals = 2}) {
    if (value is num) {
      return value.toStringAsFixed(decimals);
    }

    return 'N/A';
  }

  String percentage(dynamic value) {
    if (value is num) {
      return '${value.toStringAsFixed(2)}%';
    }

    return 'N/A';
  }

  double progressValue(dynamic value) {
    if (value is num) {
      return (value / 100).clamp(0.0, 1.0).toDouble();
    }

    return 0;
  }

  // ==========================================================
  // LOAD ANALYTICS
  // ==========================================================

  Future<void> loadAnalytics() async {
    setState(() {
      loading = true;
      errorMessage = null;
    });

    try {
      final result = await ApiService.getAcademicAnalytics(
        studentId: widget.studentId,
        accessToken: widget.accessToken,
      );

      if (result['success'] != true) {
        throw Exception('Unable to generate Academic Analytics.');
      }

      if (!mounted) return;

      setState(() {
        analyticsData = result;
        loading = false;
      });
    } catch (error) {
      if (!mounted) return;

      String message = error.toString().replaceFirst('Exception: ', '');

      if (message.contains('TimeoutException')) {
        message = 'The request timed out. Please try again.';
      }

      if (message.contains('ClientException') ||
          message.contains('SocketException')) {
        message = 'Unable to connect to the Analytics server.';
      }

      setState(() {
        errorMessage = message;
        loading = false;
      });
    }
  }

  // ==========================================================
  // SHARED UI
  // ==========================================================

  Widget panel(Widget child) {
    return Container(
      margin: const EdgeInsets.only(bottom: 16),
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: const Color(0xFFE5E5E7)),
      ),
      child: child,
    );
  }

  Widget sectionTitle(String title, IconData icon) {
    return Row(
      children: [
        Icon(icon, color: navy, size: 22),
        const SizedBox(width: 10),
        Expanded(
          child: Text(
            title,
            style: const TextStyle(
              color: navy,
              fontSize: 18,
              fontWeight: FontWeight.w800,
            ),
          ),
        ),
      ],
    );
  }

  Widget notice(String message, {bool warning = false}) {
    final color = warning ? const Color(0xFF9A6700) : blue;

    return Container(
      width: double.infinity,
      margin: const EdgeInsets.only(bottom: 14),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: warning ? const Color(0xFFFFF5DF) : const Color(0xFFEEF3FF),
        borderRadius: BorderRadius.circular(12),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(
            warning ? Icons.warning_amber_rounded : Icons.info_outline,
            color: color,
            size: 20,
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Text(
              message,
              style: TextStyle(color: color, height: 1.5, fontSize: 12),
            ),
          ),
        ],
      ),
    );
  }

  Widget metricCard({
    required String label,
    required String value,
    required String subtitle,
    required IconData icon,
    required Color color,
  }) {
    return Container(
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: color,
        borderRadius: BorderRadius.circular(16),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, color: navy, size: 25),
          const SizedBox(height: 16),
          Text(
            label.toUpperCase(),
            style: const TextStyle(
              fontSize: 11,
              fontWeight: FontWeight.w600,
              color: Colors.black54,
            ),
          ),
          const SizedBox(height: 8),
          Text(
            value,
            style: const TextStyle(
              color: navy,
              fontSize: 28,
              fontWeight: FontWeight.w800,
            ),
          ),
          const SizedBox(height: 5),
          Text(
            subtitle,
            style: const TextStyle(color: Colors.black54, fontSize: 12),
          ),
        ],
      ),
    );
  }

  // ==========================================================
  // OVERVIEW METRICS
  // ==========================================================

  Widget buildOverview(Map<String, dynamic> summary) {
    final cards = [
      metricCard(
        label: 'Provisional GPA',
        value: number(summary['provisional_gpa']),
        subtitle: 'Unverified / 4.00',
        icon: Icons.school_outlined,
        color: const Color(0xFFE9E4FA),
      ),
      metricCard(
        label: 'Average score',
        value: percentage(summary['average_score']),
        subtitle: 'Available recorded results',
        icon: Icons.show_chart,
        color: const Color(0xFFE2F1FA),
      ),
      metricCard(
        label: 'Highest score',
        value: percentage(summary['highest_score']),
        subtitle: 'Best recorded result',
        icon: Icons.emoji_events_outlined,
        color: const Color(0xFFE4F0E8),
      ),
      metricCard(
        label: 'Enrolled credits',
        value: display(summary['total_credits']),
        subtitle: 'Current academic enrollment',
        icon: Icons.menu_book_outlined,
        color: const Color(0xFFFFECDD),
      ),
    ];

    return LayoutBuilder(
      builder: (context, constraints) {
        final columns = constraints.maxWidth >= 900
            ? 4
            : constraints.maxWidth >= 480
            ? 2
            : 1;

        final width = (constraints.maxWidth - (columns - 1) * 12) / columns;

        return Wrap(
          spacing: 12,
          runSpacing: 12,
          children: cards
              .map((card) => SizedBox(width: width, child: card))
              .toList(),
        );
      },
    );
  }

  // ==========================================================
  // SCORE COVERAGE
  // ==========================================================

  Widget buildCoverage(Map<String, dynamic> summary) {
    return panel(
      Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          sectionTitle('Academic record coverage', Icons.fact_check_outlined),
          const SizedBox(height: 18),
          Row(
            children: [
              const Expanded(child: Text('Courses with valid recorded scores')),
              Text(
                '${display(summary['scored_courses'])}'
                ' / ${display(summary['total_records'])}',
                style: const TextStyle(fontWeight: FontWeight.w700),
              ),
            ],
          ),
          const SizedBox(height: 10),
          ClipRRect(
            borderRadius: BorderRadius.circular(8),
            child: LinearProgressIndicator(
              minHeight: 10,
              value: progressValue(summary['score_coverage_pct']),
              backgroundColor: const Color(0xFFEDF0F4),
              color: green,
            ),
          ),
          const SizedBox(height: 8),
          Text(
            '${percentage(summary['score_coverage_pct'])}'
            ' score coverage',
            style: const TextStyle(color: Colors.black54, fontSize: 12),
          ),
          const SizedBox(height: 16),
          Wrap(
            spacing: 20,
            runSpacing: 8,
            children: [
              Text(
                'Missing scores: '
                '${display(summary['missing_score_count'])}',
              ),
              Text(
                'Invalid scores: '
                '${display(summary['invalid_score_count'])}',
              ),
            ],
          ),
        ],
      ),
    );
  }

  // ==========================================================
  // COURSE PERFORMANCE CHART
  // ==========================================================

  Widget buildCoursePerformance(
    List<Map<String, dynamic>> courses,
    double threshold,
  ) {
    return panel(
      Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          sectionTitle('Course performance', Icons.bar_chart_rounded),
          const SizedBox(height: 8),
          const Text(
            'Compare your available recorded course scores.',
            style: TextStyle(color: Colors.black54, fontSize: 13),
          ),
          const SizedBox(height: 20),

          if (courses.isEmpty) const Text('No course records are available.'),

          ...courses.map((course) {
            final score = course['average_score'];

            final Color color;

            if (score is! num) {
              color = Colors.grey;
            } else if (score < threshold) {
              color = const Color(0xFFCC6666);
            } else if (score >= 80) {
              color = green;
            } else {
              color = blue;
            }

            return Padding(
              padding: const EdgeInsets.only(bottom: 20),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Expanded(
                        child: Text(
                          display(course['course_name']),
                          style: const TextStyle(
                            fontWeight: FontWeight.w600,
                            fontSize: 13,
                          ),
                        ),
                      ),
                      const SizedBox(width: 12),
                      Text(
                        percentage(score),
                        style: TextStyle(
                          color: color,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 5),
                  Text(
                    '${display(course['course_id'])}'
                    ' · ${display(course['credit_hours'])}'
                    ' credits',
                    style: const TextStyle(fontSize: 11, color: Colors.black54),
                  ),
                  const SizedBox(height: 9),
                  if (score is num)
                    Stack(
                      children: [
                        ClipRRect(
                          borderRadius: BorderRadius.circular(7),
                          child: LinearProgressIndicator(
                            minHeight: 13,
                            value: progressValue(score),
                            backgroundColor: const Color(0xFFEDF0F4),
                            color: color,
                          ),
                        ),
                        Positioned.fill(
                          child: LayoutBuilder(
                            builder: (context, constraints) {
                              return Stack(
                                children: [
                                  Positioned(
                                    left:
                                        constraints.maxWidth * threshold / 100,
                                    top: 0,
                                    bottom: 0,
                                    child: Container(width: 2, color: navy),
                                  ),
                                ],
                              );
                            },
                          ),
                        ),
                      ],
                    )
                  else
                    const Text(
                      'Recorded score unavailable',
                      style: TextStyle(fontSize: 12, color: Colors.black54),
                    ),
                ],
              ),
            );
          }),

          Text(
            'Reference line: ${threshold.toStringAsFixed(0)}%'
            ' university passing threshold.',
            style: const TextStyle(color: Colors.black54, fontSize: 12),
          ),
        ],
      ),
    );
  }

  // ==========================================================
  // GRADE DISTRIBUTION
  // ==========================================================

  Widget buildGradeDistribution(List<Map<String, dynamic>> distribution) {
    final visibleGrades = <Map<String, dynamic>>[];

    for (int i = 0; i < distribution.length; i++) {
      final row = distribution[i];

      if ((row['count'] as num? ?? 0) > 0) {
        visibleGrades.add({
          ...row,
          'color': chartColors[i % chartColors.length],
        });
      }
    }

    final total = visibleGrades.fold<int>(
      0,
      (sum, row) => sum + (row['count'] as num).toInt(),
    );

    return panel(
      Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          sectionTitle('Estimated grade distribution', Icons.donut_large),
          const SizedBox(height: 16),

          if (total == 0)
            const Text('No valid scores are available for classification.')
          else ...[
            Center(
              child: SizedBox(
                width: 210,
                height: 210,
                child: Stack(
                  alignment: Alignment.center,
                  children: [
                    CustomPaint(
                      size: const Size(210, 210),
                      painter: _GradeDonutPainter(
                        grades: visibleGrades,
                        total: total,
                      ),
                    ),
                    Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Text(
                          total.toString(),
                          style: const TextStyle(
                            fontSize: 32,
                            fontWeight: FontWeight.w800,
                            color: navy,
                          ),
                        ),
                        const Text(
                          'Scored records',
                          style: TextStyle(fontSize: 12, color: Colors.black54),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 20),

            ...visibleGrades.map((grade) {
              return Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: Row(
                  children: [
                    Container(
                      width: 12,
                      height: 12,
                      decoration: BoxDecoration(
                        color: grade['color'] as Color,
                        borderRadius: BorderRadius.circular(3),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Text(
                        display(grade['letter_grade']),
                        style: const TextStyle(fontWeight: FontWeight.w600),
                      ),
                    ),
                    Text('${grade['count']}'),
                    const SizedBox(width: 18),
                    SizedBox(
                      width: 70,
                      child: Text(
                        percentage(grade['percentage']),
                        textAlign: TextAlign.right,
                      ),
                    ),
                  ],
                ),
              );
            }),
          ],

          const SizedBox(height: 8),
          const Text(
            'Letter grades are estimated using the university '
            'grading scale, not verified final results.',
            style: TextStyle(fontSize: 12, color: Colors.black54),
          ),
        ],
      ),
    );
  }

  // ==========================================================
  // PASSING THRESHOLD COMPARISON
  // ==========================================================

  Widget buildThresholdComparison(
    Map<String, dynamic> summary,
    double threshold,
  ) {
    return panel(
      Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          sectionTitle('Passing threshold comparison', Icons.track_changes),
          const SizedBox(height: 18),

          Text(
            percentage(summary['threshold_alignment_pct']),
            style: const TextStyle(
              fontSize: 32,
              fontWeight: FontWeight.w800,
              color: navy,
            ),
          ),

          const SizedBox(height: 6),

          Text(
            'Recorded scores meeting the '
            '${threshold.toStringAsFixed(0)}% threshold',
            style: const TextStyle(color: Colors.black54, fontSize: 12),
          ),

          const SizedBox(height: 16),

          ClipRRect(
            borderRadius: BorderRadius.circular(8),
            child: LinearProgressIndicator(
              value: progressValue(summary['threshold_alignment_pct']),
              minHeight: 12,
              color: green,
              backgroundColor: const Color(0xFFEDF0F4),
            ),
          ),

          const SizedBox(height: 16),

          Wrap(
            spacing: 24,
            runSpacing: 10,
            children: [
              Text(
                'Meeting threshold: '
                '${display(summary['above_passing_threshold'])}',
              ),
              Text(
                'Below threshold: '
                '${display(summary['below_passing_threshold'])}',
              ),
            ],
          ),

          const SizedBox(height: 16),

          const Text(
            'This comparison does not establish official '
            'course pass or fail decisions.',
            style: TextStyle(color: Colors.black54, fontSize: 12),
          ),
        ],
      ),
    );
  }

  // ==========================================================
  // SEMESTER ANALYSIS
  // ==========================================================

  Widget buildSemesterAnalysis(List<Map<String, dynamic>> semesters) {
    return panel(
      Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          sectionTitle('Semester performance', Icons.timeline),
          const SizedBox(height: 18),

          if (semesters.isEmpty) const Text('No academic terms are available.'),

          ...semesters.map((semester) {
            return Container(
              width: double.infinity,
              margin: const EdgeInsets.only(bottom: 12),
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                color: background,
                borderRadius: BorderRadius.circular(12),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    '${display(semester['academic_year'])}'
                    ' · Term ${display(semester['semester'])}',
                    style: const TextStyle(fontWeight: FontWeight.w700),
                  ),
                  const SizedBox(height: 12),
                  Text(
                    '${number(semester['provisional_gpa'])}'
                    ' / 4.00',
                    style: const TextStyle(
                      fontSize: 26,
                      fontWeight: FontWeight.w800,
                      color: navy,
                    ),
                  ),
                  const Text(
                    'Provisional term GPA',
                    style: TextStyle(fontSize: 12, color: Colors.black54),
                  ),
                  const SizedBox(height: 14),
                  Wrap(
                    spacing: 18,
                    runSpacing: 10,
                    children: [
                      Text(
                        'Average: '
                        '${percentage(semester['average_score'])}',
                      ),
                      Text(
                        'Courses: '
                        '${display(semester['unique_courses'])}',
                      ),
                      Text(
                        'Credits: '
                        '${display(semester['total_credits'])}',
                      ),
                    ],
                  ),
                ],
              ),
            );
          }),

          if (semesters.length < 2)
            notice(
              'Historical GPA progression is unavailable. '
              'At least two comparable academic terms '
              'are needed to establish a trend.',
            )
          else
            notice(
              'Term summaries are shown individually. '
              'Historical progression requires verified '
              'chronological academic records.',
            ),
        ],
      ),
    );
  }

  // ==========================================================
  // ASSESSMENT ANALYSIS
  // ==========================================================

  Widget buildAssessments(Map<String, dynamic> assessments) {
    const labels = {
      'quizzes': 'Quizzes',
      'assignments': 'Assignments',
      'midterm': 'Midterm',
      'final_exam': 'Final exam',
    };

    final hasAssessments = assessments.values.any(
      (item) => asMap(item)['available'] == true,
    );

    return panel(
      Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          sectionTitle('Assessment breakdown', Icons.assignment_outlined),
          const SizedBox(height: 16),

          if (!hasAssessments)
            notice(
              'Individual assessment marks are unavailable '
              'for your current academic records. Imported '
              'total scores are analyzed separately.',
            )
          else ...[
            ...labels.entries.map((entry) {
              final item = asMap(assessments[entry.key]);

              return Padding(
                padding: const EdgeInsets.only(bottom: 14),
                child: Row(
                  children: [
                    Expanded(child: Text(entry.value)),
                    Text(
                      item['available'] == true
                          ? number(item['average_raw_score'])
                          : 'Unavailable',
                      style: const TextStyle(fontWeight: FontWeight.w700),
                    ),
                    const SizedBox(width: 10),
                    Text(
                      '${display(item['record_count'])} records',
                      style: const TextStyle(
                        color: Colors.black54,
                        fontSize: 11,
                      ),
                    ),
                  ],
                ),
              );
            }),
            const SizedBox(height: 8),
            const Text(
              'Values are raw assessment marks. '
              'Percentage comparisons are unavailable '
              'until assessment maxima are verified.',
              style: TextStyle(fontSize: 12, color: Colors.black54),
            ),
          ],
        ],
      ),
    );
  }

  // ==========================================================
  // PERSONALIZED INSIGHTS
  // ==========================================================

  Widget buildInsights(List<Map<String, dynamic>> insights) {
    return panel(
      Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          sectionTitle(
            'Personalized academic insights',
            Icons.lightbulb_outline,
          ),
          const SizedBox(height: 8),
          const Text(
            'Study guidance based on your available scores.',
            style: TextStyle(color: Colors.black54, fontSize: 12),
          ),
          const SizedBox(height: 18),

          if (insights.isEmpty)
            const Text('No additional insights are available.'),

          ...insights.map((insight) {
            final type = insight['type'];

            final Color color;
            final IconData icon;

            if (type == 'strength') {
              color = green;
              icon = Icons.trending_up;
            } else if (type == 'attention') {
              color = const Color(0xFFB45309);
              icon = Icons.warning_amber_rounded;
            } else if (type == 'improvement') {
              color = blue;
              icon = Icons.lightbulb_outline;
            } else {
              color = Colors.grey;
              icon = Icons.info_outline;
            }

            return Container(
              margin: const EdgeInsets.only(bottom: 12),
              padding: const EdgeInsets.all(14),
              decoration: BoxDecoration(
                color: background,
                borderRadius: BorderRadius.circular(12),
              ),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Icon(icon, color: color, size: 24),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          display(insight['title']),
                          style: TextStyle(
                            color: color,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                        const SizedBox(height: 6),
                        Text(
                          display(insight['message']),
                          style: const TextStyle(fontSize: 13, height: 1.5),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            );
          }),
        ],
      ),
    );
  }

  // ==========================================================
  // DATA QUALITY AND LIMITATIONS
  // ==========================================================

  Widget buildDataQuality(
    Map<String, dynamic> quality,
    Map<String, dynamic> support,
  ) {
    final limitations = quality['limitations'] as List? ?? [];

    return panel(
      Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          sectionTitle(
            'Data availability and reliability',
            Icons.verified_user_outlined,
          ),
          const SizedBox(height: 16),

          Wrap(
            spacing: 20,
            runSpacing: 12,
            children: [
              Text(
                'Imported scores: '
                '${display(quality['imported_score_count'])}',
              ),
              Text(
                'Calculated totals: '
                '${display(quality['calculated_score_count'])}',
              ),
              Text(
                'Available terms: '
                '${display(quality['available_term_count'])}',
              ),
            ],
          ),

          const SizedBox(height: 18),

          const Divider(),

          availabilityRow(
            'Verified official results',
            quality['official_results_verified'] == true,
          ),
          availabilityRow(
            'Attendance information',
            quality['attendance_available'] == true,
          ),
          availabilityRow(
            'Study hours',
            quality['study_hours_available'] == true,
          ),
          availabilityRow(
            'LMS engagement',
            quality['lms_activity_available'] == true,
          ),
          availabilityRow(
            'Assignment completion rate',
            quality['assignment_completion_available'] == true,
          ),
          availabilityRow(
            'Academic risk classification',
            quality['academic_risk_score_available'] == true,
          ),

          const SizedBox(height: 14),

          notice(display(support['message']), warning: true),

          ExpansionTile(
            tilePadding: EdgeInsets.zero,
            title: const Text(
              'Understanding these limitations',
              style: TextStyle(fontWeight: FontWeight.w600, fontSize: 13),
            ),
            children: limitations.map((item) {
              return Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Icon(
                      Icons.info_outline,
                      size: 16,
                      color: Colors.black54,
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        item.toString(),
                        style: const TextStyle(
                          fontSize: 12,
                          color: Colors.black54,
                          height: 1.5,
                        ),
                      ),
                    ),
                  ],
                ),
              );
            }).toList(),
          ),
        ],
      ),
    );
  }

  Widget availabilityRow(String label, bool available) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 7),
      child: Row(
        children: [
          Icon(
            available
                ? Icons.check_circle_outline
                : Icons.remove_circle_outline,
            color: available ? green : Colors.grey,
            size: 18,
          ),
          const SizedBox(width: 10),
          Expanded(child: Text(label, style: const TextStyle(fontSize: 13))),
          Text(
            available ? 'Available' : 'Unavailable',
            style: TextStyle(
              color: available ? green : Colors.black54,
              fontSize: 12,
            ),
          ),
        ],
      ),
    );
  }

  // ==========================================================
  // RESPONSIVE TWO-COLUMN LAYOUT
  // ==========================================================

  Widget responsivePair(Widget first, Widget second) {
    return LayoutBuilder(
      builder: (context, constraints) {
        if (constraints.maxWidth >= 850) {
          return Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(child: first),
              const SizedBox(width: 16),
              Expanded(child: second),
            ],
          );
        }

        return Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [first, second],
        );
      },
    );
  }

  // ==========================================================
  // MAIN CONTENT
  // ==========================================================

  Widget buildContent() {
    if (loading) {
      return const Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            CircularProgressIndicator(color: blue),
            SizedBox(height: 16),
            Text('Analyzing your academic records...'),
          ],
        ),
      );
    }

    if (errorMessage != null) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(30),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(
                Icons.error_outline,
                size: 44,
                color: Colors.redAccent,
              ),
              const SizedBox(height: 16),
              Text(errorMessage!, textAlign: TextAlign.center),
              const SizedBox(height: 14),
              OutlinedButton.icon(
                onPressed: loadAnalytics,
                icon: const Icon(Icons.refresh),
                label: const Text('Try again'),
              ),
            ],
          ),
        ),
      );
    }

    final data = analyticsData ?? {};

    final student = asMap(data['student']);
    final summary = asMap(data['summary']);
    final quality = asMap(data['data_quality']);

    final threshold = (data['passing_threshold'] as num).toDouble();

    return SingleChildScrollView(
      padding: const EdgeInsets.fromLTRB(24, 8, 24, 30),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const Text(
            'Understand your academic performance',
            style: TextStyle(
              fontSize: 24,
              fontWeight: FontWeight.w800,
              color: navy,
            ),
          ),

          const SizedBox(height: 8),

          Text(
            '${display(student['department'])}'
            ' · Year ${display(student['academic_year'])}',
            style: const TextStyle(color: Colors.black54, fontSize: 13),
          ),

          const SizedBox(height: 20),

          notice(display(data['notice'])),

          buildOverview(summary),

          const SizedBox(height: 20),

          buildCoverage(summary),

          responsivePair(
            buildCoursePerformance(
              asMaps(data['course_performance']),
              threshold,
            ),
            buildGradeDistribution(asMaps(data['grade_distribution'])),
          ),

          responsivePair(
            buildThresholdComparison(summary, threshold),
            buildSemesterAnalysis(asMaps(data['semester_summaries'])),
          ),

          responsivePair(
            buildInsights(asMaps(data['insights'])),
            buildAssessments(asMap(data['assessment_summary'])),
          ),

          buildDataQuality(quality, asMap(data['academic_support'])),

          const Text(
            'Academic Analytics is informational and read-only. '
            'No academic records have been modified.',
            textAlign: TextAlign.center,
            style: TextStyle(fontSize: 12, color: Colors.black54),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: background,
      appBar: AppBar(
        backgroundColor: background,
        foregroundColor: navy,
        elevation: 0,
        title: const Text(
          'Academic Analytics',
          style: TextStyle(fontWeight: FontWeight.w800),
        ),
        actions: [
          IconButton(
            tooltip: 'Refresh analytics',
            onPressed: loading ? null : loadAnalytics,
            icon: const Icon(Icons.refresh),
          ),
          const SizedBox(width: 12),
        ],
      ),
      body: buildContent(),
    );
  }
}

// ============================================================
// NATIVE FLUTTER DONUT CHART
// ============================================================

class _GradeDonutPainter extends CustomPainter {
  final List<Map<String, dynamic>> grades;
  final int total;

  _GradeDonutPainter({required this.grades, required this.total});

  @override
  void paint(Canvas canvas, Size size) {
    if (total <= 0) return;

    final center = Offset(size.width / 2, size.height / 2);

    final radius = math.min(size.width, size.height) / 2 - 18;

    final rect = Rect.fromCircle(center: center, radius: radius);

    double startAngle = -math.pi / 2;

    for (final grade in grades) {
      final count = (grade['count'] as num).toDouble();

      final sweepAngle = count / total * 2 * math.pi;

      final paint = Paint()
        ..color = grade['color'] as Color
        ..style = PaintingStyle.stroke
        ..strokeWidth = 30
        ..strokeCap = StrokeCap.butt;

      canvas.drawArc(rect, startAngle, sweepAngle, false, paint);

      startAngle += sweepAngle;
    }
  }

  @override
  bool shouldRepaint(covariant _GradeDonutPainter oldDelegate) {
    return oldDelegate.grades != grades || oldDelegate.total != total;
  }
}
