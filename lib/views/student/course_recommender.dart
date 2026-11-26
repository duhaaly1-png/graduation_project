import 'package:flutter/material.dart';

import '../../services/api_service.dart';

class CourseRecommender extends StatefulWidget {
  final String studentId;
  final String accessToken;

  const CourseRecommender({
    super.key,
    required this.studentId,
    required this.accessToken,
  });

  @override
  State<CourseRecommender> createState() => _CourseRecommenderState();
}

class _CourseRecommenderState extends State<CourseRecommender> {
  static const Color primaryColor = Color(0xFF7565B5);
  static const Color backgroundColor = Color(0xFFF7F7F5);
  static const Color textColor = Color(0xFF253047);

  bool _isLoading = true;
  String? _error;
  Map<String, dynamic>? _data;

  int _topN = 6;

  @override
  void initState() {
    super.initState();
    _loadRecommendations();
  }

  // ==========================================
  // FETCH RECOMMENDATIONS
  // ==========================================

  Future<void> _loadRecommendations() async {
    setState(() {
      _isLoading = true;
      _error = null;
    });

    try {
      final data = await ApiService.getCourseRecommendations(
        studentId: widget.studentId,
        accessToken: widget.accessToken,
        topN: _topN,
      );

      if (!mounted) return;

      setState(() {
        _data = data;
        _isLoading = false;
      });
    } catch (e) {
      if (!mounted) return;

      setState(() {
        _error = e.toString().replaceFirst('Exception: ', '');
        _isLoading = false;
      });
    }
  }

  // ==========================================
  // MAIN SCREEN
  // ==========================================

  @override
  Widget build(BuildContext context) {
    return Container(
      color: backgroundColor,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _buildHeader(),
          Expanded(child: _buildBody()),
        ],
      ),
    );
  }

  // ==========================================
  // HEADER
  // ==========================================

  Widget _buildHeader() {
    return Padding(
      padding: const EdgeInsets.fromLTRB(24, 16, 24, 12),
      child: Row(
        children: [
          Container(
            padding: const EdgeInsets.all(14),
            decoration: BoxDecoration(
              color: const Color(0xFFECE8FA),
              borderRadius: BorderRadius.circular(16),
            ),
            child: const Icon(
              Icons.auto_awesome_rounded,
              color: primaryColor,
              size: 28,
            ),
          ),
          const SizedBox(width: 16),
          const Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Course Recommender',
                  style: TextStyle(
                    fontSize: 26,
                    fontWeight: FontWeight.bold,
                    color: textColor,
                  ),
                ),
                SizedBox(height: 5),
                Text(
                  'Discover suitable courses based on '
                  'your academic profile.',
                  style: TextStyle(fontSize: 14, color: Colors.blueGrey),
                ),
              ],
            ),
          ),
          IconButton(
            onPressed: _isLoading ? null : _loadRecommendations,
            tooltip: 'Refresh recommendations',
            icon: const Icon(Icons.refresh_rounded, color: primaryColor),
          ),
        ],
      ),
    );
  }

  // ==========================================
  // BODY STATES
  // ==========================================

  Widget _buildBody() {
    if (_isLoading) {
      return const Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            CircularProgressIndicator(color: primaryColor),
            SizedBox(height: 18),
            Text(
              'Finding suitable courses for you...',
              style: TextStyle(color: Colors.blueGrey),
            ),
          ],
        ),
      );
    }

    if (_error != null) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(
                Icons.error_outline_rounded,
                size: 52,
                color: Colors.redAccent,
              ),
              const SizedBox(height: 16),
              const Text(
                'Unable to load recommendations',
                style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
              ),
              const SizedBox(height: 10),
              Text(_error!, textAlign: TextAlign.center),
              const SizedBox(height: 20),
              ElevatedButton.icon(
                onPressed: _loadRecommendations,
                icon: const Icon(Icons.refresh),
                label: const Text('Try again'),
              ),
            ],
          ),
        ),
      );
    }

    final data = _data ?? {};

    final recommendations = (data['recommendations'] as List? ?? [])
        .whereType<Map<String, dynamic>>()
        .toList();

    final totalCredits = recommendations.fold<double>(
      0,
      (total, course) =>
          total + ((course['credit_hours'] as num?)?.toDouble() ?? 0),
    );

    return SingleChildScrollView(
      padding: const EdgeInsets.fromLTRB(24, 8, 24, 24),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _buildProfileCard(data),

          const SizedBox(height: 14),

          _buildSummaryCards(
            eligible: data['eligible_courses'] ?? 0,
            recommended: recommendations.length,
            credits: totalCredits,
          ),

          const SizedBox(height: 18),

          _buildSectionHeader(
            recommendations.length,
            data['eligible_courses'] ?? 0,
          ),

          const SizedBox(height: 16),

          if (recommendations.isEmpty)
            _buildEmptyState()
          else
            LayoutBuilder(
              builder: (context, constraints) {
                final columns = constraints.maxWidth >= 1200
                    ? 3
                    : constraints.maxWidth >= 720
                    ? 2
                    : 1;
                const gap = 14.0;
                final width =
                    (constraints.maxWidth - gap * (columns - 1)) / columns;
                return Wrap(
                  spacing: gap,
                  runSpacing: gap,
                  children: [
                    for (final entry in recommendations.asMap().entries)
                      SizedBox(
                        width: width,
                        child: _buildCourseCard(entry.value, entry.key + 1),
                      ),
                  ],
                );
              },
            ),

          const SizedBox(height: 16),

          _buildNotice(
            data['notice']?.toString() ?? 'Recommendations are advisory.',
          ),
        ],
      ),
    );
  }

  // ==========================================
  // STUDENT PROFILE
  // ==========================================

  Widget _buildProfileCard(Map<String, dynamic> data) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        gradient: const LinearGradient(
          colors: [Color(0xFF7565B5), Color(0xFF9788CE)],
        ),
        borderRadius: BorderRadius.circular(18),
      ),
      child: Row(
        children: [
          const Icon(Icons.school_outlined, color: Colors.white, size: 30),
          const SizedBox(width: 18),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'Your Academic Profile',
                  style: TextStyle(color: Colors.white70, fontSize: 13),
                ),
                const SizedBox(height: 7),
                Text(
                  data['program']?.toString() ?? 'Your Program',
                  style: const TextStyle(
                    color: Colors.white,
                    fontSize: 20,
                    fontWeight: FontWeight.bold,
                  ),
                ),
                const SizedBox(height: 7),
                Text(
                  'Academic Year '
                  '${data['academic_year'] ?? '-'}',
                  style: const TextStyle(color: Colors.white, fontSize: 14),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  // ==========================================
  // SUMMARY CARDS
  // ==========================================

  Widget _buildSummaryCards({
    required dynamic eligible,
    required int recommended,
    required double credits,
  }) {
    return LayoutBuilder(
      builder: (context, constraints) {
        final cards = [
          _buildStatCard(
            title: 'Eligible Courses',
            value: eligible.toString(),
            icon: Icons.menu_book_rounded,
            color: const Color(0xFFECE8FA),
            iconColor: primaryColor,
          ),
          _buildStatCard(
            title: 'Recommended',
            value: recommended.toString(),
            icon: Icons.auto_awesome_rounded,
            color: const Color(0xFFE0F3E9),
            iconColor: const Color(0xFF378568),
          ),
          _buildStatCard(
            title: 'Suggested Credits',
            value: credits.toStringAsFixed(credits % 1 == 0 ? 0 : 1),
            icon: Icons.school_rounded,
            color: const Color(0xFFFFEFDA),
            iconColor: const Color(0xFFB77A30),
          ),
        ];

        if (constraints.maxWidth < 600) {
          return Column(
            children: cards.map((card) {
              return Padding(
                padding: const EdgeInsets.only(bottom: 12),
                child: card,
              );
            }).toList(),
          );
        }

        return Row(
          children: [
            Expanded(child: cards[0]),
            const SizedBox(width: 16),
            Expanded(child: cards[1]),
            const SizedBox(width: 16),
            Expanded(child: cards[2]),
          ],
        );
      },
    );
  }

  Widget _buildStatCard({
    required String title,
    required String value,
    required IconData icon,
    required Color color,
    required Color iconColor,
  }) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: color,
        borderRadius: BorderRadius.circular(16),
      ),
      child: Row(
        children: [
          Icon(icon, color: iconColor, size: 25),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  value,
                  style: const TextStyle(
                    fontSize: 25,
                    fontWeight: FontWeight.bold,
                    color: textColor,
                  ),
                ),
                Text(
                  title,
                  style: const TextStyle(fontSize: 12, color: textColor),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  // ==========================================
  // RECOMMENDATIONS SECTION
  // ==========================================

  Widget _buildSectionHeader(int count, dynamic eligible) {
    return SizedBox(
      width: double.infinity,
      child: Wrap(
        alignment: WrapAlignment.spaceBetween,
        crossAxisAlignment: WrapCrossAlignment.center,
        spacing: 20,
        runSpacing: 12,
        children: [
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text(
                'Recommended for You',
                style: TextStyle(
                  fontSize: 20,
                  fontWeight: FontWeight.bold,
                  color: textColor,
                ),
              ),
              Text(
                '$count of $eligible eligible courses',
                style: const TextStyle(fontSize: 12, color: Colors.blueGrey),
              ),
            ],
          ),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 14),
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(10),
              border: Border.all(color: const Color(0xFFE5E7EF)),
            ),
            child: DropdownButtonHideUnderline(
              child: DropdownButton<int>(
                value: _topN,
                items: [3, 6, 8, 10, 20].map((number) {
                  return DropdownMenuItem<int>(
                    value: number,
                    child: Text('Top $number courses'),
                  );
                }).toList(),
                onChanged: (value) {
                  if (value == null) return;

                  setState(() {
                    _topN = value;
                  });

                  _loadRecommendations();
                },
              ),
            ),
          ),
        ],
      ),
    );
  }

  // ==========================================
  // INDIVIDUAL COURSE CARD
  // ==========================================

  Widget _buildCourseCard(Map<String, dynamic> course, int rank) {
    final isCore = course['is_required'] == true;

    final score = (course['score'] as num?)?.toDouble() ?? 0;

   final maxScore = (course['max_score'] as num?)?.toDouble() ?? 125.0;

    final progress = maxScore > 0
        ? (score / maxScore).clamp(0.0, 1.0).toDouble()
        : 0.0;

    final reasons = (course['reasons'] as List? ?? [])
        .map((reason) => reason.toString())
        .toList();

    final credits = (course['credit_hours'] as num?)?.toDouble() ?? 0;

    final accent = isCore ? primaryColor : const Color(0xFF378568);

    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: const Color(0xFFE8EAF1)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              _buildTag('#$rank', accent),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  course['course_id']?.toString() ?? '-',
                  style: const TextStyle(fontSize: 12, color: Colors.blueGrey),
                ),
              ),
              Text(
                '${score.toStringAsFixed(0)}/${maxScore.toStringAsFixed(0)}',
                style: TextStyle(
                  fontSize: 17,
                  fontWeight: FontWeight.bold,
                  color: accent,
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          ConstrainedBox(
            constraints: const BoxConstraints(minHeight: 44),
            child: Text(
              course['course_name']?.toString() ?? 'Course',
              style: const TextStyle(
                fontSize: 17,
                fontWeight: FontWeight.bold,
                color: textColor,
              ),
            ),
          ),
          Wrap(
            spacing: 8,
            runSpacing: 6,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              Text(
                '${credits.toStringAsFixed(credits % 1 == 0 ? 0 : 1)} credits · Year ${course['academic_year'] ?? '-'}',
                style: const TextStyle(fontSize: 12, color: Colors.blueGrey),
              ),
              _buildTag(isCore ? 'Core' : 'Elective', accent),
              if ((course['tags'] as List? ?? []).contains('Retake Priority'))
                _buildTag('Retake Priority', Colors.deepOrange),
            ],
          ),
          const SizedBox(height: 12),
          const Text(
            'Priority score',
            style: TextStyle(fontSize: 11, color: Colors.blueGrey),
          ),
          const SizedBox(height: 5),
          ClipRRect(
            borderRadius: BorderRadius.circular(8),
            child: LinearProgressIndicator(
              value: progress,
              minHeight: 5,
              color: accent,
              backgroundColor: const Color(0xFFF0F1F6),
            ),
          ),
          const SizedBox(height: 8),
          ExpansionTile(
            key: PageStorageKey('reasons-${course['course_id']}'),
            tilePadding: EdgeInsets.zero,
            childrenPadding: const EdgeInsets.only(bottom: 8),
            shape: const Border(),
            collapsedShape: const Border(),
            title: Text(
              'Why this course?',
              style: TextStyle(
                fontSize: 13,
                fontWeight: FontWeight.w600,
                color: accent,
              ),
            ),
            children: [
              if (reasons.isEmpty) const Text('No explanation provided.'),
              for (final reason in reasons)
                Padding(
                  padding: const EdgeInsets.only(bottom: 6),
                  child: Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Icon(
                        Icons.check_circle_outline,
                        color: Color(0xFF378568),
                        size: 16,
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Text(
                          reason,
                          style: const TextStyle(
                            fontSize: 12,
                            color: Colors.blueGrey,
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildTag(String label, Color color) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
      decoration: BoxDecoration(
        color: color.withAlpha(25),
        borderRadius: BorderRadius.circular(8),
      ),
      child: Text(
        label,
        style: TextStyle(
          color: color,
          fontSize: 12,
          fontWeight: FontWeight.w600,
        ),
      ),
    );
  }

  // ==========================================
  // EMPTY STATE
  // ==========================================

  Widget _buildEmptyState() {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(36),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(16),
      ),
      child: const Column(
        children: [
          Icon(Icons.menu_book_outlined, size: 48, color: Colors.blueGrey),
          SizedBox(height: 16),
          Text(
            'No eligible courses found',
            style: TextStyle(
              fontSize: 18,
              fontWeight: FontWeight.bold,
              color: textColor,
            ),
          ),
          SizedBox(height: 10),
          Text(
            'There are currently no recommendations '
            'based on your academic records and '
            'curriculum requirements.',
            textAlign: TextAlign.center,
            style: TextStyle(color: Colors.blueGrey),
          ),
        ],
      ),
    );
  }

  // ==========================================
  // ADVISORY NOTICE
  // ==========================================

  Widget _buildNotice(String notice) {
    return Container(
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: const Color(0xFFEFF3FC),
        borderRadius: BorderRadius.circular(12),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Icon(Icons.info_outline_rounded, color: Color(0xFF5674B5)),
          const SizedBox(width: 12),
          Expanded(
            child: Text(
              notice,
              style: const TextStyle(
                fontSize: 13,
                height: 1.5,
                color: Color(0xFF526484),
              ),
            ),
          ),
        ],
      ),
    );
  }
}
