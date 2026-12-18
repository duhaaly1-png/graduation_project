import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;

import '../../services/api_service.dart';

class StudentAcademicJourney extends StatefulWidget {
  final String studentId;
  final String accessToken;
  final bool isArabic;
  const StudentAcademicJourney({
    super.key,
    required this.studentId,
    required this.accessToken,
    required this.isArabic,
  });
  @override
  State<StudentAcademicJourney> createState() => _StudentAcademicJourneyState();
}

class _StudentAcademicJourneyState extends State<StudentAcademicJourney> {
  static const navy = Color(0xFF202D43);
  static const blue = Color(0xFF345D98);
  static const muted = Color(0xFF64748B);
  static const line = Color(0xFFE2E7EF);
  Map<String, dynamic>? _data;
  bool _busy = false;
  bool _extended = false;
  String? _error;
  String t(String en, String ar) => widget.isArabic ? ar : en;
  Map<String, dynamic> obj(dynamic v) =>
      v is Map<String, dynamic> ? v : <String, dynamic>{};
  List<dynamic> items(dynamic v) => v is List ? v : <dynamic>[];
  String val(dynamic v) => v?.toString() ?? '—';
  String number(dynamic v) {
    final n = double.tryParse(val(v));
    if (n == null || !n.isFinite) return '—';
    return n == n.roundToDouble() ? n.toStringAsFixed(0) : n.toStringAsFixed(2);
  }

  String ch(dynamic v) => '${number(v)} ${t('CH', 'س.م.')}';
  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load({bool? extended}) async {
    if (_busy || !mounted) return;
    final requested = extended ?? _extended;
    setState(() {
      _busy = true;
      _error = null;
      _data = null;
    });
    try {
      final uri = Uri.parse(
        '${ApiService.baseUrl}/students/${Uri.encodeComponent(widget.studentId)}/academic-journey',
      );
      final res = await http
          .post(
            uri,
            headers: {
              'Authorization': 'Bearer ${widget.accessToken}',
              'Content-Type': 'application/json',
              'Accept': 'application/json',
            },
            body: jsonEncode({'request_extended': requested}),
          )
          .timeout(const Duration(seconds: 90));
      if (!mounted) return;
      if (res.statusCode != 200) {
        setState(() {
          _error = res.statusCode == 401 || res.statusCode == 403
              ? t(
                  'Access denied or session expired. Sign in again.',
                  'انتهت الجلسة أو لا تملك صلاحية الوصول. سجل الدخول مرة أخرى.',
                )
              : res.statusCode == 503
              ? t(
                  'Planner is temporarily unavailable. Try again.',
                  'المخطط غير متاح مؤقتًا. حاول مرة أخرى.',
                )
              : t(
                  'Unable to load your academic journey (${res.statusCode}).',
                  'تعذر تحميل المسار الأكاديمي (${res.statusCode}).',
                );
        });
        return;
      }
      final decoded = jsonDecode(utf8.decode(res.bodyBytes));
      if (decoded is! Map<String, dynamic> ||
          decoded['planning_only'] != true ||
          decoded['registration_authorized'] != false ||
          decoded['graduation_certified'] != false) {
        throw const FormatException('Unexpected plan response');
      }
      final context = obj(decoded['student_context']);
      final student = obj(context['student'] ?? decoded['student']);
      if (student['student_id'] != widget.studentId)
        throw const FormatException('Unexpected student');
      final status = decoded['status'];
      if ((status == 'optimal' || status == 'feasible') &&
          (obj(decoded['audit'])['valid'] != true ||
              decoded['semesters'] is! List)) {
        throw const FormatException('Unaudited plan');
      }
      if (!mounted) return;
      setState(() {
        _data = decoded;
        _extended = obj(decoded['workload'])['extended_granted'] == true;
      });
    } on TimeoutException {
      if (mounted)
        setState(
          () => _error = t(
            'Planning request timed out. Please retry.',
            'انتهت مهلة الطلب. يرجى المحاولة مرة أخرى.',
          ),
        );
    } catch (_) {
      if (mounted)
        setState(
          () => _error = t(
            'Unable to retrieve a valid plan. Check the backend and retry.',
            'تعذر استرجاع خطة صالحة. تحقق من الخادم وحاول مرة أخرى.',
          ),
        );
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Widget panel(Widget child) => Container(
    width: double.infinity,
    padding: const EdgeInsets.all(20),
    decoration: BoxDecoration(
      color: Colors.white,
      border: Border.all(color: line),
      borderRadius: BorderRadius.circular(16),
    ),
    child: child,
  );
  Widget heading(String title) => Text(
    title,
    style: const TextStyle(
      fontSize: 19,
      fontWeight: FontWeight.w700,
      color: navy,
    ),
  );
  Widget note(String s) =>
      Text(s, style: const TextStyle(fontSize: 13, color: muted, height: 1.55));
  Widget metric(String label, String value, IconData icon) => SizedBox(
    width: 220,
    child: panel(
      Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, color: blue),
          const SizedBox(height: 12),
          Text(label, style: const TextStyle(color: muted, fontSize: 13)),
          const SizedBox(height: 6),
          Text(
            value,
            style: const TextStyle(
              fontSize: 23,
              fontWeight: FontWeight.w700,
              color: navy,
            ),
          ),
        ],
      ),
    ),
  );
  String classification(dynamic c) {
    switch (c) {
      case 'half_load':
        return t('Half load', 'عبء دراسي مخفض');
      case 'regular_load':
        return t('Regular load', 'عبء دراسي عادي');
      case 'extended_eligible':
        return t('Extended eligible', 'مؤهل لعبء دراسي إضافي');
      default:
        return t('Undetermined', 'غير محدد');
    }
  }

  String statusText(dynamic s) {
    switch (s) {
      case 'optimal':
        return t('Optimal primary plan', 'خطة أساسية مثلى');
      case 'feasible':
        return t('Validated feasible plan', 'خطة قابلة للتنفيذ تم التحقق منها');
      case 'gpa_unavailable':
        return t(
          'GPA unavailable. Credit eligibility cannot be determined.',
          'المعدل غير متاح، ولا يمكن تحديد الحد المسموح للساعات.',
        );
      case 'unsupported_program':
        return t(
          'Planning is not yet available for your program.',
          'التخطيط غير متاح حاليًا لبرنامجك.',
        );
      case 'infeasible':
        return t(
          'No feasible plan under the current curriculum constraints.',
          'لا توجد خطة قابلة للتنفيذ ضمن قيود المنهج الحالية.',
        );
      default:
        return t(
          'No validated plan found. Please retry.',
          'لم يتم العثور على خطة صالحة. يرجى المحاولة مرة أخرى.',
        );
    }
  }

  Widget term(Map<String, dynamic> term, dynamic limit) {
    final cap = double.tryParse(val(limit)) ?? 0;
    final load = double.tryParse(val(term['credit_hours'])) ?? 0;
    final courses = items(term['courses']);
    return Container(
      margin: const EdgeInsets.only(bottom: 12),
      decoration: BoxDecoration(
        color: Colors.white,
        border: Border.all(color: line),
        borderRadius: BorderRadius.circular(14),
      ),
      child: ExpansionTile(
        key: ValueKey('term-${term['semester_index']}'),
        initiallyExpanded: term['semester_index'] == 1,
        tilePadding: const EdgeInsets.symmetric(horizontal: 18, vertical: 8),
        childrenPadding: const EdgeInsets.fromLTRB(18, 0, 18, 16),
        leading: CircleAvatar(
          backgroundColor: navy,
          foregroundColor: Colors.white,
          child: Text(val(term['semester_index'])),
        ),
        title: Text(
          '${t('Future semester', 'الفصل المستقبلي')} ${val(term['semester_index'])}',
          style: const TextStyle(fontWeight: FontWeight.bold, color: navy),
        ),
        subtitle: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const SizedBox(height: 6),
            Text(
              '${ch(term['credit_hours'])} / ${ch(limit)} · ${courses.length} ${t('courses', 'مقررات')}',
            ),
            const SizedBox(height: 6),
            LinearProgressIndicator(
              value: cap > 0 ? (load / cap).clamp(0.0, 1.0).toDouble() : 0.0,
              backgroundColor: line,
              color: blue,
            ),
          ],
        ),
        children: courses.map((raw) {
          final c = obj(raw);
          final prereqs = items(c['prerequisites']);
          final descendants = c['outstanding_required_descendants'];
          return Padding(
            padding: const EdgeInsets.symmetric(vertical: 8),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Divider(height: 1),
                const SizedBox(height: 10),
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            val(c['course_title']),
                            style: const TextStyle(
                              fontWeight: FontWeight.w600,
                              color: navy,
                            ),
                          ),
                          const SizedBox(height: 4),
                          note(
                            '${val(c['course_code'])} · ${c['required'] == true ? t('Core', 'إجباري') : t('Elective', 'اختياري')}',
                          ),
                          note(
                            '${t('Prerequisites', 'المتطلبات السابقة')}: ${prereqs.isEmpty ? t('None', 'لا يوجد') : prereqs.join(', ')}',
                          ),
                          if (descendants is num && descendants > 0)
                            note(
                              '${t('Unlocks through prerequisite chains', 'يفتح عبر سلسلة المتطلبات')} $descendants ${t('outstanding core courses', 'مقررات إجبارية متبقية')}',
                            ),
                        ],
                      ),
                    ),
                    const SizedBox(width: 12),
                    Text(
                      ch(c['credit_hours']),
                      style: const TextStyle(
                        fontWeight: FontWeight.bold,
                        color: blue,
                      ),
                    ),
                  ],
                ),
              ],
            ),
          );
        }).toList(),
      ),
    );
  }

  Widget content(Map<String, dynamic> d) {
    final w = obj(d['workload']);
    final a = obj(d['audit']);
    final ctx = obj(d['student_context']);
    final student = obj(ctx['student'] ?? d['student']);
    final assumed = items(d['assumed_completed_courses']);
    final blocked = items(d['blocked_courses']);
    final gaps = obj(ctx['candidate_missing_prerequisite_evidence']);
    final terms = items(d['semesters']);
    final valid =
        a['valid'] == true &&
        (d['status'] == 'optimal' || d['status'] == 'feasible');
    final gpa = double.tryParse(val(w['gpa']));
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        panel(
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              heading(val(student['full_name'])),
              note(
                '${val(student['student_id'])} · ${val(d['program_name'] ?? student['department'])}',
              ),
              const SizedBox(height: 12),
              note(
                t(
                  'Conditional planning only. Official cumulative GPA and earned credits are unavailable.',
                  'خطة مشروطة فقط. المعدل الرسمي والساعات المكتسبة غير متاحة.',
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 16),
        Wrap(
          spacing: 12,
          runSpacing: 12,
          children: [
            metric(
              t('Estimated GPA / 4', 'المعدل التقديري / ٤'),
              gpa == null ? '—' : gpa.toStringAsFixed(3),
              Icons.insights_outlined,
            ),
            metric(
              t('Academic load', 'العبء الدراسي'),
              classification(w['classification']),
              Icons.school_outlined,
            ),
            metric(
              t('Planning credit limit', 'حد الساعات للتخطيط'),
              ch(w['planning_credit_limit']),
              Icons.speed,
            ),
            if (valid)
              metric(
                t('Future semesters', 'الفصول المستقبلية'),
                number(a['semester_count']),
                Icons.calendar_month,
              ),
            if (valid)
              metric(
                t('Remaining planned credits', 'الساعات المتبقية في الخطة'),
                ch(a['planned_credits']),
                Icons.route,
              ),
          ],
        ),
        const SizedBox(height: 16),
        if (w['extended_eligible'] == true) ...[
          panel(
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              value: _extended,
              onChanged: _busy ? null : (v) => _load(extended: v),
              title: Text(
                t('Request extended workload', 'طلب عبء دراسي إضافي'),
              ),
              subtitle: note(
                '${ch(w['default_credit_limit'])} → ${ch(w['maximum_eligible_credits'])} · ${t('Provisional eligibility', 'أهلية تقديرية')}',
              ),
            ),
          ),
          const SizedBox(height: 16),
        ],
        panel(
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              heading(t('Planning assumptions', 'افتراضات التخطيط')),
              const SizedBox(height: 8),
              note(
                t(
                  'Recorded passing scores may be assumed completed for this plan only. Planned courses are assumed available and passed; the credit limit is held constant. No registration or graduation is authorized.',
                  'قد تُعامل الدرجات الناجحة المسجلة كمقررات مكتملة لأغراض الخطة فقط. تفترض الخطة توفر المقررات واجتيازها وثبات حد الساعات. لا تمنح الخطة صلاحية التسجيل أو اعتماد التخرج.',
                ),
              ),
              if (d['curriculum_core_credits'] != null) ...[
                const SizedBox(height: 8),
                note(
                  '${t('Stored core credits', 'الساعات الإجبارية المسجلة بالمنهج')}: ${ch(d['curriculum_core_credits'])} · ${t('Conditional elective target', 'الساعات الاختيارية المستهدفة مشروطًا')}: ${ch(d['elective_target_credits'])}',
                ),
                note(
                  t(
                    'Curriculum totals and elective subgroup requirements need reconciliation.',
                    'تحتاج إجماليات المنهج ومتطلبات مجموعات الاختيارات إلى مراجعة.',
                  ),
                ),
              ],
              if (ctx.isNotEmpty) ...[
                const SizedBox(height: 8),
                note(
                  '${t('Assumed passed courses (not confirmed)', 'مقررات مفترض اجتيازها (غير مؤكدة)')}: ${assumed.isEmpty ? t('None', 'لا يوجد') : assumed.join(', ')}',
                ),
              ],
              if (gaps.isNotEmpty) ...[
                const SizedBox(height: 8),
                note(
                  t(
                    'Missing historical prerequisite evidence:',
                    'أدلة المتطلبات السابقة التاريخية غير متاحة:',
                  ),
                ),
                ...gaps.entries.map(
                  (e) => note('${e.key}: ${items(e.value).join(', ')}'),
                ),
              ],
              if (blocked.isNotEmpty) ...[
                const SizedBox(height: 8),
                note(
                  '${t('Blocked courses', 'مقررات مستبعدة بسبب القيود')}: ${blocked.join(', ')}',
                ),
              ],
              if (items(ctx['ambiguous_repeat_courses']).isNotEmpty)
                note(
                  '${t('Ambiguous repeated courses', 'مقررات مكررة تحتاج مراجعة')}: ${items(ctx['ambiguous_repeat_courses']).join(', ')}',
                ),
              if (!widget.isArabic && items(d['assumptions']).isNotEmpty)
                ExpansionTile(
                  tilePadding: EdgeInsets.zero,
                  title: const Text('Full planning assumptions'),
                  children: items(d['assumptions'])
                      .map(
                        (v) => Padding(
                          padding: const EdgeInsets.only(bottom: 6),
                          child: note(val(v)),
                        ),
                      )
                      .toList(),
                ),
            ],
          ),
        ),
        const SizedBox(height: 20),
        heading(t('Your academic roadmap', 'مسارك الأكاديمي')),
        const SizedBox(height: 6),
        note(statusText(d['status'])),
        const SizedBox(height: 12),
        if (valid) ...[
          if (terms.isEmpty)
            panel(
              note(
                t(
                  'No outstanding courses under the current conditional plan. This does not certify graduation.',
                  'لا توجد مقررات متبقية وفق الخطة المشروطة الحالية. لا يُعد ذلك اعتمادًا للتخرج.',
                ),
              ),
            ),
          ...terms.map((v) => term(obj(v), w['planning_credit_limit'])),
        ] else
          panel(note(statusText(d['status']))),
      ],
    );
  }

  @override
  Widget build(BuildContext context) => Directionality(
    textDirection: widget.isArabic ? TextDirection.rtl : TextDirection.ltr,
    child: Scaffold(
      backgroundColor: const Color(0xFFF4F6F9),
      appBar: AppBar(
        backgroundColor: navy,
        foregroundColor: Colors.white,
        title: Text(t('Academic Journey Planner', 'مخطط المسار الأكاديمي')),
        actions: [
          IconButton(
            tooltip: t('Refresh plan', 'تحديث الخطة'),
            onPressed: _busy ? null : () => _load(),
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 1180),
            child: SingleChildScrollView(
              padding: const EdgeInsets.all(24),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    t('Your path forward', 'مسارك نحو المستقبل'),
                    style: const TextStyle(
                      fontSize: 28,
                      fontWeight: FontWeight.bold,
                      color: navy,
                    ),
                  ),
                  const SizedBox(height: 6),
                  note(
                    t(
                      'Personalized, prerequisite-aware semester planning.',
                      'تخطيط شخصي للفصول الدراسية يراعي المتطلبات السابقة.',
                    ),
                  ),
                  const SizedBox(height: 24),
                  if (_busy)
                    panel(
                      Column(
                        children: [
                          const LinearProgressIndicator(),
                          const SizedBox(height: 18),
                          Text(
                            t(
                              'Generating your academic journey…',
                              'جاري إنشاء مسارك الأكاديمي…',
                            ),
                          ),
                          const SizedBox(height: 6),
                          note(
                            t(
                              'The backend is optimizing and validating your course sequence.',
                              'يقوم الخادم بتحسين ترتيب المقررات والتحقق منه.',
                            ),
                          ),
                        ],
                      ),
                    ),
                  if (_error != null)
                    panel(
                      Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(_error!),
                          const SizedBox(height: 12),
                          FilledButton.icon(
                            onPressed: () => _load(),
                            icon: const Icon(Icons.refresh),
                            label: Text(t('Retry', 'إعادة المحاولة')),
                          ),
                        ],
                      ),
                    ),
                  if (_data != null) content(_data!),
                ],
              ),
            ),
          ),
        ),
      ),
    ),
  );
}
