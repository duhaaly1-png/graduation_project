import 'dart:convert';

import 'package:http/http.dart' as http;

class ApiService {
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
  // GET STUDENT ACADEMIC SUMMARY (JWT PROTECTED)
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
  // SIMULATE SEMESTER GPA (JWT PROTECTED)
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
  // GET STUDENT ACADEMIC HISTORY (JWT PROTECTED)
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
  // ATTENDANCE APIs (INSTRUCTOR)
  // ==========================================

  // 1. GET INSTRUCTOR COURSES
  static Future<List<Map<String, dynamic>>> getInstructorCourses({
    required String accessToken,
  }) async {
    final url = Uri.parse('$baseUrl/attendance/instructors/me/courses');

    final response = await http.get(
      url,
      headers: {
        'Authorization': 'Bearer $accessToken',
        'Accept': 'application/json',
      },
    ).timeout(const Duration(seconds: 15));

    if (response.statusCode == 200) {
      final data = jsonDecode(response.body) as List<dynamic>;
      return data
          .map((item) => Map<String, dynamic>.from(item as Map))
          .toList();
    }

    throw Exception(
      'Failed to load instructor courses: ${response.statusCode} ${response.body}',
    );
  }

  // 2. GET STUDENTS IN A SECTION
  static Future<Map<String, dynamic>> getSectionStudents({
    required String accessToken,
    required String sectionId,
    required int courseSiteId,
  }) async {
    final url = Uri.parse(
      '$baseUrl/attendance/instructors/me/sections/$sectionId/students',
    ).replace(
      queryParameters: {'course_site_id': courseSiteId.toString()},
    );

    final response = await http.get(
      url,
      headers: {
        'Authorization': 'Bearer $accessToken',
        'Accept': 'application/json',
      },
    ).timeout(const Duration(seconds: 15));

    if (response.statusCode == 200) {
      return jsonDecode(response.body) as Map<String, dynamic>;
    }

    throw Exception(
      'Failed to load section students: ${response.statusCode} ${response.body}',
    );
  }

  // 3. MARK ATTENDANCE
  static Future<Map<String, dynamic>> markAttendance({
    required String accessToken,
    required int courseSiteId,
    required String sectionId,
    required String sessionDate,
    required List<Map<String, String>> attendance,
  }) async {
    final url = Uri.parse(
      '$baseUrl/attendance/instructors/me/attendance',
    );

    final response = await http.post(
      url,
      headers: {
        'Authorization': 'Bearer $accessToken',
        'Content-Type': 'application/json',
        'Accept': 'application/json',
      },
      body: jsonEncode({
        'course_site_id': courseSiteId,
        'section_id': sectionId,
        'session_date': sessionDate,
        'attendance': attendance,
      }),
    ).timeout(const Duration(seconds: 15));

    if (response.statusCode == 200) {
      return jsonDecode(response.body) as Map<String, dynamic>;
    }

    throw Exception(
      'Failed to save attendance: ${response.statusCode} ${response.body}',
    );
  }

  // 4. GET SECTION ATTENDANCE
  static Future<Map<String, dynamic>> getSectionAttendance({
    required String accessToken,
    required String sectionId,
    required int courseSiteId,
    required String sessionDate,
  }) async {
    final url = Uri.parse(
      '$baseUrl/attendance/instructors/me/sections/$sectionId/attendance',
    ).replace(
      queryParameters: {
        'course_site_id': courseSiteId.toString(),
        'session_date': sessionDate,
      },
    );

    final response = await http.get(
      url,
      headers: {
        'Authorization': 'Bearer $accessToken',
        'Accept': 'application/json',
      },
    ).timeout(const Duration(seconds: 15));

    if (response.statusCode == 200) {
      return jsonDecode(response.body) as Map<String, dynamic>;
    }

    throw Exception(
      'Failed to load attendance: ${response.statusCode} ${response.body}',
    );
  }

  // AI chatbot endpoints use the authenticated main API on port 8001.
  static Future<Map<String, dynamic>> getChatbotCourses(
    String studentId,
    String accessToken,
  ) async {
    final encodedId = Uri.encodeComponent(studentId);
    final response = await http.get(
      Uri.parse('$baseUrl/students/$encodedId/chatbot/courses'),
      headers: {
        'Authorization': 'Bearer $accessToken',
        'Accept': 'application/json',
      },
    ).timeout(const Duration(seconds: 20));
    return _decodeChatbotResponse(response);
  }

  static Future<Map<String, dynamic>> sendOriginalChatbotMessage(
    String studentId,
    String accessToken, {
    required String prompt,
    String? courseCode,
  }) async {
    final encodedId = Uri.encodeComponent(studentId);
    final payload = <String, dynamic>{'prompt': prompt.trim()};
    if (courseCode != null) payload['course_code'] = courseCode;

    final response = await http.post(
      Uri.parse('$baseUrl/students/$encodedId/chatbot/original'),
      headers: {
        'Authorization': 'Bearer $accessToken',
        'Content-Type': 'application/json; charset=utf-8',
        'Accept': 'application/json',
      },
      body: jsonEncode(payload),
    ).timeout(const Duration(seconds: 450));
    return _decodeChatbotResponse(response);
  }

  static Map<String, dynamic> _decodeChatbotResponse(http.Response response) {
    Map<String, dynamic> data;
    try {
      final decoded = jsonDecode(utf8.decode(response.bodyBytes));
      if (decoded is! Map) throw const FormatException('Invalid chatbot response');
      data = Map<String, dynamic>.from(decoded);
    } catch (_) {
      throw Exception('The chatbot service returned an invalid response.');
    }

    if (response.statusCode == 200) return data;
    if (response.statusCode == 401) {
      throw Exception('Your session has expired. Please sign in again.');
    }
    if (response.statusCode == 403) {
      throw Exception('You are not authorized to access this information.');
    }
    if (response.statusCode == 404 || response.statusCode == 422) {
      throw Exception(data['detail']?.toString() ?? 'Check the selected course and question.');
    }
    if (response.statusCode == 502 || response.statusCode == 503) {
      throw Exception('The AI service is busy or unavailable. Please try again.');
    }
    throw Exception('Unable to complete your request. Please try again.');
  }
}


