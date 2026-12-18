import 'dart:convert';

import 'package:http/http.dart' as http;

class ApiService {
  static Future<Map<String, dynamic>> getStudentResults({
    required String studentId,
    required String accessToken,
  }) async {
    final url = Uri.parse(
      '$baseUrl/students/${Uri.encodeComponent(studentId)}/results',
    );
    final response = await http
        .get(
          url,
          headers: {
            'Authorization': 'Bearer $accessToken',
            'Accept': 'application/json',
          },
        )
        .timeout(const Duration(seconds: 30));
    if (response.statusCode != 200) {
      throw Exception('Results request failed: ${response.statusCode}');
    }
    final decoded = jsonDecode(utf8.decode(response.bodyBytes));
    if (decoded is! Map<String, dynamic>) {
      throw const FormatException('Invalid results response');
    }
    return decoded;
  }

  // FastAPI backend URL
  static const String baseUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: 'http://127.0.0.1:8001',
  );

  // ==========================================
  // LOGIN USER
  // ==========================================

  static Future<Map<String, dynamic>> login({
    required String userId,
    required String password,
    required String role,
  }) async {
    final url = Uri.parse('$baseUrl/login');

    final response = await http
        .post(
          url,
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({
            'user_id': userId,
            'password': password,
            'role': role,
          }),
        )
        .timeout(const Duration(seconds: 10));

    if (response.statusCode == 200) {
      return jsonDecode(response.body) as Map<String, dynamic>;
    }

    if (response.statusCode == 401) {
      throw Exception('Invalid university ID or password');
    }

    if (response.statusCode == 400) {
      throw Exception('Invalid role selected');
    }

    if (response.statusCode == 422) {
      throw Exception('Invalid login information');
    }

    throw Exception('Login failed: ${response.statusCode}');
  }

  // ==========================================
  // GET STUDENT INFORMATION (JWT PROTECTED)
  // ==========================================

  static Future<Map<String, dynamic>> getStudent(
    String studentId,
    String accessToken,
  ) async {
    final url = Uri.parse('$baseUrl/students/$studentId');

    final response = await http
        .get(url, headers: {'Authorization': 'Bearer $accessToken'})
        .timeout(const Duration(seconds: 10));

    if (response.statusCode == 200) {
      return jsonDecode(response.body) as Map<String, dynamic>;
    }

    if (response.statusCode == 401) {
      throw Exception('Session expired or invalid. Please log in again.');
    }

    if (response.statusCode == 403) {
      throw Exception('Access denied. You cannot view this student.');
    }

    if (response.statusCode == 404) {
      throw Exception('Student not found');
    }

    throw Exception('Failed to load student: ${response.statusCode}');
  }

  // ==========================================
  // GET STUDENT ACADEMIC SUMMARY
  // ==========================================

  static Future<Map<String, dynamic>> getAcademicSummary(
    String studentId,
    String accessToken,
  ) async {
    final url = Uri.parse('$baseUrl/students/$studentId/academic-summary');

    final response = await http
        .get(url, headers: {'Authorization': 'Bearer $accessToken'})
        .timeout(const Duration(seconds: 10));

    if (response.statusCode == 200) {
      return jsonDecode(response.body) as Map<String, dynamic>;
    }

    if (response.statusCode == 401) {
      throw Exception('Session expired or invalid. Please log in again.');
    }

    if (response.statusCode == 403) {
      throw Exception('Access denied. You cannot view this academic summary.');
    }

    if (response.statusCode == 404) {
      throw Exception('Academic summary not found');
    }

    throw Exception('Failed to load academic summary: ${response.statusCode}');
  }

  // ==========================================
  // SIMULATE SEMESTER GPA
  // ==========================================

  static Future<Map<String, dynamic>> simulateGpa({
    required String studentId,
    required String accessToken,
    required List<Map<String, String>> courses,
  }) async {
    final url = Uri.parse('$baseUrl/students/$studentId/simulate-gpa');

    final response = await http
        .post(
          url,
          headers: {
            'Authorization': 'Bearer $accessToken',
            'Content-Type': 'application/json',
          },
          body: jsonEncode({'courses': courses}),
        )
        .timeout(const Duration(seconds: 10));

    if (response.statusCode == 200) {
      return jsonDecode(response.body) as Map<String, dynamic>;
    }

    if (response.statusCode == 401) {
      throw Exception('Session expired. Please log in again.');
    }

    if (response.statusCode == 403) {
      throw Exception('Access denied.');
    }

    if (response.statusCode == 404) {
      throw Exception('Student or course not found.');
    }

    if (response.statusCode == 422) {
      throw Exception('Invalid GPA simulation information.');
    }

    throw Exception('GPA simulation failed: ${response.statusCode}');
  }

  // ==========================================
  // GET ENROLLED COURSES
  // ==========================================

  static Future<List<Map<String, dynamic>>> getEnrolledCourses({
    required String studentId,
    required String accessToken,
  }) async {
    final url = Uri.parse('$baseUrl/students/$studentId/enrolled-courses');

    final response = await http
        .get(
          url,
          headers: {
            'Authorization': 'Bearer $accessToken',
            'Accept': 'application/json',
          },
        )
        .timeout(const Duration(seconds: 10));

    if (response.statusCode == 200) {
      final data = jsonDecode(response.body) as List<dynamic>;

      return data
          .map((course) => Map<String, dynamic>.from(course as Map))
          .toList();
    }

    if (response.statusCode == 401) {
      throw Exception('Session expired. Please log in again.');
    }

    if (response.statusCode == 403) {
      throw Exception('Access denied.');
    }

    throw Exception('Failed to load enrolled courses: ${response.statusCode}');
  }

  // ==========================================
  // GET STUDENT PREREQUISITE TREE
  // ==========================================

  static Future<Map<String, dynamic>> getPrerequisiteTree({
    required String studentId,
    required String accessToken,
  }) async {
    final url = Uri.parse('$baseUrl/students/$studentId/prerequisite-tree');

    final response = await http
        .get(
          url,
          headers: {
            'Authorization': 'Bearer $accessToken',
            'Accept': 'application/json',
          },
        )
        .timeout(const Duration(seconds: 15));

    if (response.statusCode == 200) {
      return jsonDecode(response.body) as Map<String, dynamic>;
    }

    if (response.statusCode == 401) {
      throw Exception('Session expired. Please log in again.');
    }

    if (response.statusCode == 403) {
      throw Exception('Access denied. You cannot view this prerequisite tree.');
    }

    if (response.statusCode == 404) {
      throw Exception('Student or curriculum not found.');
    }

    throw Exception('Failed to load prerequisite tree: ${response.statusCode}');
  }

  // ==========================================
  // GET STUDENT ACADEMIC HISTORY
  // ==========================================

  static Future<Map<String, dynamic>> getAcademicHistory({
    required String studentId,
    required String accessToken,
  }) async {
    final url = Uri.parse('$baseUrl/students/$studentId/academic-history');

    final response = await http
        .get(
          url,
          headers: {
            'Authorization': 'Bearer $accessToken',
            'Accept': 'application/json',
          },
        )
        .timeout(const Duration(seconds: 10));

    if (response.statusCode == 200) {
      return jsonDecode(response.body) as Map<String, dynamic>;
    }

    if (response.statusCode == 401) {
      throw Exception('Session expired. Please log in again.');
    }

    if (response.statusCode == 403) {
      throw Exception('Access denied.');
    }

    if (response.statusCode == 404) {
      throw Exception('Student not found.');
    }

    throw Exception('Failed to load academic history: ${response.statusCode}');
  }

  // ==========================================
  // GET STUDENT GRADUATION PROGRESS
  // ==========================================

  static Future<Map<String, dynamic>> getGraduationProgress({
    required String studentId,
    required String accessToken,
  }) async {
    final url = Uri.parse('$baseUrl/students/$studentId/graduation-progress');

    final response = await http
        .get(
          url,
          headers: {
            'Authorization': 'Bearer $accessToken',
            'Accept': 'application/json',
          },
        )
        .timeout(const Duration(seconds: 10));

    if (response.statusCode == 200) {
      return jsonDecode(response.body) as Map<String, dynamic>;
    }

    if (response.statusCode == 401) {
      throw Exception('Session expired. Please log in again.');
    }

    if (response.statusCode == 403) {
      throw Exception('Access denied.');
    }

    if (response.statusCode == 404) {
      throw Exception('Student or curriculum not found.');
    }

    throw Exception(
      'Failed to load graduation progress: ${response.statusCode}',
    );
  }

  // ==========================================
  // GET COURSE RECOMMENDATIONS
  // ==========================================

  static Future<Map<String, dynamic>> getCourseRecommendations({
    required String studentId,
    required String accessToken,
    int topN = 6,
  }) async {
    final url = Uri.parse('$baseUrl/students/$studentId/recommendations')
        .replace(queryParameters: {'top_n': topN.toString()});

    final response = await http
        .get(
          url,
          headers: {
            'Authorization': 'Bearer $accessToken',
            'Accept': 'application/json',
          },
        )
        .timeout(const Duration(seconds: 15));

    if (response.statusCode == 200) {
      return jsonDecode(response.body) as Map<String, dynamic>;
    }

    if (response.statusCode == 401) {
      throw Exception('Session expired. Please log in again.');
    }

    if (response.statusCode == 403) {
      throw Exception('Access denied.');
    }

    if (response.statusCode == 404) {
      throw Exception('Student not found.');
    }

    if (response.statusCode == 422) {
      throw Exception(
        'Unable to generate recommendations for this curriculum.',
      );
    }

    throw Exception('Failed to load recommendations: ${response.statusCode}');
  }

  // ==========================================
  // SMART TIMETABLE API
  // ==========================================

  static Future<Map<String, dynamic>> _timetableRequest({
    required String studentId,
    required String accessToken,
    String endpoint = '',
    Map<String, String>? queryParameters,
    Map<String, dynamic>? body,
  }) async {
    final url = Uri.parse(
      '$baseUrl/students/${Uri.encodeComponent(studentId)}/timetable$endpoint',
    ).replace(queryParameters: queryParameters);

    final headers = <String, String>{
      'Authorization': 'Bearer $accessToken',
      'Accept': 'application/json',
    };

    final http.Response response;

    if (body != null) {
      headers['Content-Type'] = 'application/json';

      response = await http
          .post(url, headers: headers, body: jsonEncode(body))
          .timeout(const Duration(seconds: 30));
    } else {
      response = await http
          .get(url, headers: headers)
          .timeout(const Duration(seconds: 15));
    }

    if (response.statusCode == 200) {
      return jsonDecode(utf8.decode(response.bodyBytes))
          as Map<String, dynamic>;
    }

    String? detail;

    try {
      final decoded = jsonDecode(utf8.decode(response.bodyBytes));

      if (decoded is Map && decoded['detail'] is String) {
        detail = decoded['detail'] as String;
      }
    } catch (_) {
      // Use a safe fallback message for non-JSON responses.
    }

    switch (response.statusCode) {
      case 401:
        throw Exception('Session expired. Please log in again.');

      case 403:
        throw Exception('Access denied. You cannot access this timetable.');

      case 404:
        throw Exception(detail ?? 'Timetable information is unavailable.');

      case 422:
        throw Exception(
          detail ?? 'Invalid timetable selection or preferences.',
        );

      case 500:
        throw Exception('Unable to process the timetable request safely.');

      case 503:
        throw Exception(
          detail ?? 'Timetable service is temporarily unavailable.',
        );

      default:
        throw Exception('Timetable request failed: ${response.statusCode}');
    }
  }

  // ==========================================
  // MY TIMETABLE
  // ==========================================

  static Future<Map<String, dynamic>> getMyTimetable({
    required String studentId,
    required String accessToken,
  }) {
    return _timetableRequest(studentId: studentId, accessToken: accessToken);
  }

  // ==========================================
  // AVAILABLE TIMETABLE FILTERS
  // ==========================================

  static Future<Map<String, dynamic>> getTimetableFilters({
    required String studentId,
    required String accessToken,
  }) {
    return _timetableRequest(
      studentId: studentId,
      accessToken: accessToken,
      endpoint: '/filters',
    );
  }

  // ==========================================
  // ALL GROUPS TIMETABLE
  // ==========================================

  static Future<Map<String, dynamic>> getGroupTimetable({
    required String studentId,
    required String accessToken,
    required String departmentId,
    required int yearLevel,
    required int groupNumber,
    String subgroup = 'All',
  }) {
    return _timetableRequest(
      studentId: studentId,
      accessToken: accessToken,
      endpoint: '/groups',
      queryParameters: {
        'department_id': departmentId,
        'year_level': yearLevel.toString(),
        'group_number': groupNumber.toString(),
        'subgroup': subgroup,
      },
    );
  }

  // ==========================================
  // AI PERSONAL TIMETABLE OPTIMIZATION
  // ==========================================

  static Future<Map<String, dynamic>> optimizeTimetable({
    required String studentId,
    required String accessToken,
    String mode = 'current_courses',
    String preferredPeriod = 'Any',
    List<String> preferredDaysOff = const [],
    String density = 'balanced',
    int? targetCredits,
    bool allowGroupMixing = true,
    List<String> excludedSectionIds = const [],
  }) {
    if (mode != 'current_courses' && mode != 'recommended_courses') {
      throw ArgumentError('Invalid optimization mode.');
    }

    if (mode == 'current_courses' && targetCredits != null) {
      throw ArgumentError('Current academic credits cannot be overridden.');
    }

    if (targetCredits != null && (targetCredits < 1 || targetCredits > 21)) {
      throw ArgumentError('Target credits must be between 1 and 21.');
    }

    final preferences = <String, dynamic>{
      'preferred_period': preferredPeriod,
      'preferred_days_off': preferredDaysOff,
      'density': density,
      'allow_group_mixing': allowGroupMixing,
      'excluded_section_ids': excludedSectionIds,
    };

    if (mode == 'recommended_courses') {
      preferences['target_credits'] = targetCredits ?? 18;
    }

    return _timetableRequest(
      studentId: studentId,
      accessToken: accessToken,
      endpoint: '/optimize',
      body: {'mode': mode, 'preferences': preferences},
    );
  }

  // ==========================================
  // ACADEMIC ANALYTICS
  // ==========================================

  static Future<Map<String, dynamic>> getAcademicAnalytics({
    required String studentId,
    required String accessToken,
  }) async {
    final url = Uri.parse(
      '$baseUrl/students/${Uri.encodeComponent(studentId)}/analytics',
    );

    final response = await http
        .get(
          url,
          headers: {
            'Authorization': 'Bearer $accessToken',
            'Accept': 'application/json',
          },
        )
        .timeout(const Duration(seconds: 15));

    if (response.statusCode == 200) {
      return jsonDecode(utf8.decode(response.bodyBytes))
          as Map<String, dynamic>;
    }

    switch (response.statusCode) {
      case 401:
        throw Exception('Session expired. Please log in again.');

      case 403:
        throw Exception('Access denied.');

      case 404:
        throw Exception('Academic records are unavailable.');

      case 500:
        throw Exception('Academic records could not be analyzed safely.');

      case 503:
        throw Exception('Academic Analytics is temporarily unavailable.');

      default:
        throw Exception('Failed to load analytics: ${response.statusCode}');
    }
  }

  // ==========================================
  // AI CHATBOT - GET AVAILABLE COURSES
  // ==========================================

  static Future<Map<String, dynamic>> getChatbotCourses(
    String studentId,
    String accessToken,
  ) async {
    final encodedId = Uri.encodeComponent(studentId);

    final response = await http
        .get(
          Uri.parse('$baseUrl/students/$encodedId/chatbot/courses'),
          headers: {
            'Authorization': 'Bearer $accessToken',
            'Accept': 'application/json',
          },
        )
        .timeout(const Duration(seconds: 20));

    return _decodeChatbotResponse(response);
  }

  // ==========================================
  // AI CHATBOT - SEND MESSAGE
  // ==========================================

  static Future<Map<String, dynamic>> sendChatbotMessage(
    String studentId,
    String accessToken, {
    required String prompt,
    required String mode,
    String? courseCode,
  }) async {
    final encodedId = Uri.encodeComponent(studentId);

    final payload = <String, dynamic>{
      'prompt': prompt.trim(),
      'mode': mode,
      'course_code': ?courseCode,
    };

    final response = await http
        .post(
          Uri.parse('$baseUrl/students/$encodedId/chatbot'),
          headers: {
            'Authorization': 'Bearer $accessToken',
            'Content-Type': 'application/json; charset=utf-8',
            'Accept': 'application/json',
          },
          body: jsonEncode(payload),
        )
        .timeout(const Duration(seconds: 420));

    return _decodeChatbotResponse(response);
  }

  // ==========================================
  // AI CHATBOT - RESPONSE AND ERROR HANDLING
  // ==========================================

  static Map<String, dynamic> _decodeChatbotResponse(http.Response response) {
    Map<String, dynamic> data;

    try {
      final decoded = jsonDecode(utf8.decode(response.bodyBytes));

      if (decoded is! Map) {
        throw const FormatException('Invalid chatbot response');
      }

      data = Map<String, dynamic>.from(decoded);
    } catch (_) {
      throw Exception('The chatbot service returned an invalid response.');
    }

    switch (response.statusCode) {
      case 200:
        return data;

      case 401:
        throw Exception('Your session has expired. Please sign in again.');

      case 403:
        throw Exception('You are not authorized to access this information.');

      case 404:
        throw Exception(
          data['detail']?.toString() ?? 'The requested course was not found.',
        );

      case 422:
        throw Exception(
          data['detail'] is String
              ? data['detail']
              : 'Please check your question and course selection.',
        );

      case 502:
      case 503:
        throw Exception(
          'The AI service is busy or unavailable. Please try again.',
        );

      default:
        throw Exception('Unable to complete your request. Please try again.');
    }
  }

  // Original teammate chatbot.
  static Future<Map<String, dynamic>> sendOriginalChatbotMessage(
    String studentId,
    String accessToken, {
    required String prompt,
    String? courseCode,
  }) async {
    final encodedId = Uri.encodeComponent(studentId);

    final payload = <String, dynamic>{
      'prompt': prompt.trim(),
      'course_code': ?courseCode,
    };

    final response = await http
        .post(
          Uri.parse('$baseUrl/students/$encodedId/chatbot/original'),
          headers: {
            'Authorization': 'Bearer $accessToken',
            'Content-Type': 'application/json; charset=utf-8',
            'Accept': 'application/json',
          },
          body: jsonEncode(payload),
        )
        .timeout(const Duration(seconds: 450));

    return _decodeChatbotResponse(response);
  }
}
