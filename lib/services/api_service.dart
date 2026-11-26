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
}
