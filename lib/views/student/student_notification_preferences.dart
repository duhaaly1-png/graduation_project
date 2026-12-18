import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;

import '../../services/api_service.dart';

class StudentNotificationPreferences extends StatefulWidget {
  final String studentId;
  final String accessToken;
  final bool isArabic;

  const StudentNotificationPreferences({
    super.key,
    required this.studentId,
    required this.accessToken,
    required this.isArabic,
  });

  @override
  State<StudentNotificationPreferences> createState() =>
      _StudentNotificationPreferencesState();
}

class _StudentNotificationPreferencesState
    extends State<StudentNotificationPreferences> {
  static const navy = Color(0xFF202D43);
  static const muted = Color(0xFF64748B);
  static const blue = Color(0xFF2563EB);
  List<Map<String, dynamic>>? _rules;
  bool _busy = false;
  String? _error;
  String? _saving;
  String t(String en, String ar) => widget.isArabic ? ar : en;

  @override
  void initState() {
    super.initState();
    _request();
  }

  Future<void> _request({String? key, bool? enabled}) async {
    if (_busy || !mounted) return;
    setState(() {
      _busy = true;
      _saving = key;
      _error = null;
    });
    try {
      final suffix = key == null ? '' : '/${Uri.encodeComponent(key)}';
      final uri = Uri.parse(
        '${ApiService.baseUrl}/students/${Uri.encodeComponent(widget.studentId)}/notifications/preferences$suffix',
      );
      final headers = {
        'Authorization': 'Bearer ${widget.accessToken}',
        'Accept': 'application/json',
        'Content-Type': 'application/json',
      };
      final response =
          await (key == null
                  ? http.get(uri, headers: headers)
                  : http.patch(
                      uri,
                      headers: headers,
                      body: jsonEncode({'enabled': enabled}),
                    ))
              .timeout(const Duration(seconds: 30));
      if (response.statusCode != 200)
        throw Exception('Preferences request failed');
      final decoded = jsonDecode(utf8.decode(response.bodyBytes));
      if (decoded is! Map || decoded['preferences'] is! List)
        throw const FormatException('Invalid preferences response');
      final rows = (decoded['preferences'] as List).map((v) {
        if (v is! Map ||
            v['rule_key'] is! String ||
            v['enabled'] is! bool ||
            v['rule_enabled'] is! bool ||
            v['effective_enabled'] is! bool) {
          throw const FormatException('Invalid preference');
        }
        return Map<String, dynamic>.from(v);
      }).toList();
      if (!mounted) return;
      setState(() {
        _rules = rows;
      });
      if (key != null)
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(t('Preference saved', 'تم حفظ التفضيل'))),
        );
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _error = t(
          'Unable to confirm preferences. Refresh to check your saved settings.',
          'تعذر تأكيد التفضيلات. أعد التحميل للتحقق من الإعدادات المحفوظة.',
        );
      });
    } finally {
      if (mounted)
        setState(() {
          _busy = false;
          _saving = null;
        });
    }
  }

  String label(String key) {
    switch (key) {
      case 'recorded_results':
        return t('Academic results', 'النتائج الأكاديمية');
      case 'study_priorities':
        return t('Academic insights', 'الإرشادات الأكاديمية');
      case 'registered_timetable':
        return t('Timetable updates', 'تحديثات الجدول الدراسي');
      case 'course_recommendations':
        return t('Course recommendations', 'توصيات المقررات');
      case 'graduation_requirements':
        return t('Graduation guidance', 'إرشادات التخرج');
      default:
        return key;
    }
  }

  String description(String key) {
    switch (key) {
      case 'recorded_results':
        return t(
          'Recorded scores and changes to provisional results.',
          'الدرجات المسجلة والتغييرات في النتائج المبدئية.',
        );
      case 'study_priorities':
        return t(
          'Personalized study priorities based on your recorded scores.',
          'أولويات المذاكرة الشخصية بناءً على درجاتك المسجلة.',
        );
      case 'registered_timetable':
        return t(
          'Availability and changes to your registered class schedule.',
          'توفر الجدول الدراسي المسجل والتغييرات فيه.',
        );
      case 'course_recommendations':
        return t(
          'Changes to your eligible course recommendations.',
          'التغييرات في توصيات المقررات المؤهلة لك.',
        );
      case 'graduation_requirements':
        return t(
          'Updates to known curriculum and enrollment requirements.',
          'تحديثات متطلبات المنهج والتسجيل المعروفة.',
        );
      default:
        return t(
          'Academic notification preference.',
          'تفضيل الإشعارات الأكاديمية.',
        );
    }
  }

  IconData ruleIcon(String key) {
    switch (key) {
      case 'recorded_results':
        return Icons.assignment_outlined;
      case 'study_priorities':
        return Icons.insights_outlined;
      case 'registered_timetable':
        return Icons.calendar_today_outlined;
      case 'course_recommendations':
        return Icons.auto_awesome_outlined;
      case 'graduation_requirements':
        return Icons.school_outlined;
      default:
        return Icons.notifications_outlined;
    }
  }

  Widget _tile(Map<String, dynamic> rule) {
    final key = rule['rule_key'] as String;
    final available = rule['rule_enabled'] == true;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 12),
      child: Row(
        children: [
          Container(
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              color: const Color(0xFFE5EDFC),
              borderRadius: BorderRadius.circular(10),
            ),
            child: Icon(ruleIcon(key), color: blue),
          ),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  label(key),
                  style: const TextStyle(
                    color: navy,
                    fontWeight: FontWeight.w600,
                    fontSize: 16,
                  ),
                ),
                const SizedBox(height: 4),
                Text(
                  description(key),
                  style: const TextStyle(color: muted, height: 1.4),
                ),
                if (!available)
                  Text(
                    t(
                      'Disabled by system configuration',
                      'معطل من إعدادات النظام',
                    ),
                    style: const TextStyle(color: muted, fontSize: 12),
                  ),
              ],
            ),
          ),
          const SizedBox(width: 12),
          if (_saving == key)
            const SizedBox(
              width: 24,
              height: 24,
              child: CircularProgressIndicator(strokeWidth: 2),
            )
          else
            Switch(
              value: rule['enabled'] == true,
              onChanged: _busy || !available || _error != null
                  ? null
                  : (v) => _request(key: key, enabled: v),
            ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final rules = _rules;
    final enabled = rules?.where((r) => r['effective_enabled'] == true).length;
    return Directionality(
      textDirection: widget.isArabic ? TextDirection.rtl : TextDirection.ltr,
      child: Scaffold(
        backgroundColor: const Color(0xFFF4F6F9),
        appBar: AppBar(
          backgroundColor: Colors.white,
          foregroundColor: navy,
          title: Text(t('Notification preferences', 'تفضيلات الإشعارات')),
          actions: [
            IconButton(
              tooltip: t('Refresh settings', 'تحديث الإعدادات'),
              onPressed: _busy ? null : () => _request(),
              icon: const Icon(Icons.refresh),
            ),
          ],
        ),
        body: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 840),
            child: ListView(
              padding: const EdgeInsets.all(24),
              children: [
                Text(
                  t(
                    'Your notification preferences',
                    'تفضيلات الإشعارات الخاصة بك',
                  ),
                  style: const TextStyle(
                    color: navy,
                    fontSize: 26,
                    fontWeight: FontWeight.w800,
                  ),
                ),
                const SizedBox(height: 8),
                Text(
                  t(
                    'Choose the academic updates you receive. Changes are saved automatically.',
                    'اختر التحديثات الأكاديمية التي تتلقاها. يتم حفظ التغييرات تلقائيًا.',
                  ),
                  style: const TextStyle(color: muted),
                ),
                const SizedBox(height: 20),
                if (_busy) const LinearProgressIndicator(minHeight: 2),
                if (_error != null)
                  Padding(
                    padding: const EdgeInsets.symmetric(vertical: 12),
                    child: Row(
                      children: [
                        Expanded(
                          child: Text(
                            _error!,
                            style: const TextStyle(color: Colors.redAccent),
                          ),
                        ),
                        TextButton(
                          onPressed: _busy ? null : () => _request(),
                          child: Text(t('Retry', 'إعادة المحاولة')),
                        ),
                      ],
                    ),
                  ),
                if (rules != null)
                  Container(
                    padding: const EdgeInsets.all(20),
                    decoration: BoxDecoration(
                      color: Colors.white,
                      border: Border.all(color: const Color(0xFFE2E7EF)),
                      borderRadius: BorderRadius.circular(12),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          t(
                            '$enabled of ${rules.length} rules active',
                            '$enabled من ${rules.length} قواعد نشطة',
                          ),
                          style: const TextStyle(
                            color: navy,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                        for (final rule in rules) ...[
                          const Divider(height: 24),
                          _tile(rule),
                        ],
                      ],
                    ),
                  ),
                const SizedBox(height: 20),
                Text(
                  t(
                    'Turning off a rule stops future alerts for that rule. Existing notifications remain in your inbox. Changes observed while a rule is disabled are not replayed automatically.',
                    'يؤدي إيقاف القاعدة إلى منع الإشعارات المستقبلية الخاصة بها. تبقى الإشعارات الحالية في صندوق الوارد. لا تتم إعادة إرسال التغييرات التي تمت ملاحظتها أثناء تعطيل القاعدة تلقائيًا.',
                  ),
                  style: const TextStyle(color: muted, height: 1.5),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
