import 'package:flutter/material.dart';

import '../../services/api_service.dart';

class AIChatbot extends StatefulWidget {
  final String studentId;
  final String accessToken;

  const AIChatbot({
    super.key,
    required this.studentId,
    required this.accessToken,
  });

  @override
  State<AIChatbot> createState() => _AIChatbotState();
}

class _ChatMessage {
  final String text;
  final bool isUser;
  final bool isError;
  final Map<String, dynamic>? response;

  const _ChatMessage({
    required this.text,
    required this.isUser,
    this.isError = false,
    this.response,
  });
}

class _AIChatbotState extends State<AIChatbot> {
  static const Color navy = Color(0xFF173052);
  static const Color blue = Color(0xFF28568F);
  static const Color background = Color(0xFFF3F6FB);
  static const Color muted = Color(0xFF75849A);
  static const Color border = Color(0xFFE1E8F2);

  final TextEditingController _controller = TextEditingController();

  final ScrollController _scrollController = ScrollController();

  final List<_ChatMessage> _messages = [];

  List<Map<String, dynamic>> _courses = [];

  String? _courseCode;
  String? _catalogError;

  bool _loadingCourses = true;
  bool _sending = false;

  Map<String, String?>? _lastRequest;

  @override
  void initState() {
    super.initState();
    _loadCourses();
  }

  @override
  void dispose() {
    _controller.dispose();
    _scrollController.dispose();
    super.dispose();
  }

  // ==========================================
  // COURSE CATALOG
  // ==========================================

  Future<void> _loadCourses() async {
    if (!mounted) return;

    setState(() {
      _loadingCourses = true;
      _catalogError = null;
    });

    try {
      final response = await ApiService.getChatbotCourses(
        widget.studentId,
        widget.accessToken,
      );

      final rawCourses = response['courses'];

      if (rawCourses is! List) {
        throw Exception('Invalid course catalog.');
      }

      final uniqueCourses = <String, Map<String, dynamic>>{};

      for (final item in rawCourses) {
        if (item is! Map) continue;

        final course = Map<String, dynamic>.from(item);

        final code = course['course_code']?.toString().trim() ?? '';

        if (code.isEmpty) continue;

        uniqueCourses[code] = course;
      }

      final courses = uniqueCourses.values.toList();

      courses.sort((a, b) {
        final first = (a['course_name'] ?? a['course_title'] ?? '').toString();

        final second = (b['course_name'] ?? b['course_title'] ?? '').toString();

        return first.toLowerCase().compareTo(second.toLowerCase());
      });

      if (!mounted) return;

      setState(() {
        _courses = courses;

        if (!_courses.any((course) => course['course_code'] == _courseCode)) {
          _courseCode = null;
        }
      });
    } catch (error) {
      if (!mounted) return;

      setState(() {
        _catalogError = _friendlyError(error);
      });
    } finally {
      if (mounted) {
        setState(() {
          _loadingCourses = false;
        });
      }
    }
  }

  // ==========================================
  // ORIGINAL CHATBOT REQUEST
  // ==========================================

  Future<void> _send({bool retry = false}) async {
    if (_sending) return;

    final prompt = retry
        ? (_lastRequest?['prompt'] ?? '')
        : _controller.text.trim();

    final String? courseCode;

    if (retry) {
      courseCode = _lastRequest?['courseCode'];
    } else {
      courseCode = _courseCode;
    }

    if (prompt.trim().isEmpty) return;

    if (prompt.length > 1000) {
      _showNotice('Please keep your question within 1,000 characters.');
      return;
    }

    setState(() {
      _sending = true;

      if (retry) {
        if (_messages.isNotEmpty && _messages.last.isError) {
          _messages.removeLast();
        }
      } else {
        _messages.add(_ChatMessage(text: prompt, isUser: true));

        _controller.clear();
      }

      _lastRequest = {'prompt': prompt, 'courseCode': courseCode};
    });

    _scrollToBottom();

    try {
      // The original chatbot performs course resolution
      // and question classification on the backend.
      //
      // No frontend keywords, fixed questions,
      // or mandatory assistant modes.

      final response = await ApiService.sendOriginalChatbotMessage(
        widget.studentId,
        widget.accessToken,
        prompt: prompt,
        courseCode: courseCode,
      );

      if (!mounted) return;

      final answer = response['answer']?.toString().trim() ?? '';

      if (answer.isEmpty) {
        throw Exception('The chatbot returned an empty response.');
      }

      setState(() {
        _messages.add(
          _ChatMessage(text: answer, isUser: false, response: response),
        );
      });
    } catch (error) {
      if (!mounted) return;

      setState(() {
        _messages.add(
          _ChatMessage(
            text: _friendlyError(error),
            isUser: false,
            isError: true,
          ),
        );
      });
    } finally {
      if (mounted) {
        setState(() {
          _sending = false;
        });

        _scrollToBottom();
      }
    }
  }

  String _friendlyError(Object error) {
    final message = error.toString().replaceFirst('Exception: ', '');

    final lower = message.toLowerCase();

    if (lower.contains('timeout')) {
      return 'The chatbot is taking longer than expected. '
          'Please try again.';
    }

    if (lower.contains('socketexception') ||
        lower.contains('connection refused') ||
        lower.contains('failed host lookup') ||
        lower.contains('clientexception')) {
      return 'Unable to connect to UniMate. '
          'Please check that the backend services are running.';
    }

    return message;
  }

  void _showNotice(String message) {
    ScaffoldMessenger.of(context)
        .showSnackBar(SnackBar(content: Text(message)));
  }

  void _scrollToBottom() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted || !_scrollController.hasClients) {
        return;
      }

      _scrollController.animateTo(
        _scrollController.position.maxScrollExtent,
        duration: const Duration(milliseconds: 280),
        curve: Curves.easeOut,
      );
    });
  }

  void _clearConversation() {
    if (_sending) return;

    setState(() {
      _messages.clear();
      _controller.clear();
      _lastRequest = null;
      _courseCode = null;
    });
  }

  bool _isArabic(String value) {
    return RegExp(r'[\u0600-\u06FF]').hasMatch(value);
  }

  // ==========================================
  // SHARED UI
  // ==========================================

  Widget _panel({required Widget child}) {
    return Container(
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: border),
      ),
      child: child,
    );
  }

  // ==========================================
  // CHATBOT HEADER
  // ==========================================

  Widget _buildHeader() {
    return _panel(
      child: Row(
        children: [
          Container(
            width: 52,
            height: 52,
            decoration: BoxDecoration(
              color: const Color(0xFFE2EBFA),
              borderRadius: BorderRadius.circular(15),
            ),
            child: const Icon(Icons.smart_toy_outlined, color: blue, size: 29),
          ),
          const SizedBox(width: 15),
          const Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'UniMate AI Assistant',
                  style: TextStyle(
                    color: navy,
                    fontSize: 21,
                    fontWeight: FontWeight.bold,
                  ),
                ),
                SizedBox(height: 5),
                Text(
                  'Your academic companion',
                  style: TextStyle(color: muted, fontSize: 13),
                ),
              ],
            ),
          ),
          IconButton(
            tooltip: 'New conversation',
            onPressed: _sending ? null : _clearConversation,
            icon: const Icon(Icons.edit_note_rounded, color: blue, size: 29),
          ),
        ],
      ),
    );
  }

  // ==========================================
  // OPTIONAL COURSE CONTEXT
  // ==========================================

  Widget _buildCourseSelector() {
    return _panel(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text(
            'Course context (optional)',
            style: TextStyle(
              color: navy,
              fontWeight: FontWeight.bold,
              fontSize: 14,
            ),
          ),
          const SizedBox(height: 12),

          if (_loadingCourses)
            const LinearProgressIndicator(color: blue, minHeight: 3)
          else if (_catalogError != null)
            Row(
              children: [
                Expanded(
                  child: Text(
                    'Course catalog unavailable. '
                    'You can still type your question.',
                    style: TextStyle(color: Colors.red.shade700, fontSize: 12),
                  ),
                ),
                TextButton(
                  onPressed: _sending ? null : _loadCourses,
                  child: const Text('Retry'),
                ),
              ],
            )
          else
            DropdownButtonFormField<String>(
              key: ValueKey(_courseCode ?? 'automatic'),
              initialValue: _courseCode ?? '',
              isExpanded: true,
              decoration: InputDecoration(
                prefixIcon: const Icon(Icons.menu_book_outlined, color: blue),
                contentPadding: const EdgeInsets.symmetric(
                  horizontal: 12,
                  vertical: 13,
                ),
                border: OutlineInputBorder(
                  borderRadius: BorderRadius.circular(12),
                  borderSide: const BorderSide(color: border),
                ),
                enabledBorder: OutlineInputBorder(
                  borderRadius: BorderRadius.circular(12),
                  borderSide: const BorderSide(color: border),
                ),
              ),
              items: [
                const DropdownMenuItem<String>(
                  value: '',
                  child: Text(
                    'Automatic course detection',
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(fontSize: 13),
                  ),
                ),
                ..._courses.map((course) {
                  final name =
                      (course['course_name'] ??
                              course['course_title'] ??
                              'Course')
                          .toString();

                  final code = course['course_code'].toString();

                  final hasLectures = course['lecture_available'] == true;

                  return DropdownMenuItem<String>(
                    value: code,
                    child: Row(
                      children: [
                        Expanded(
                          child: Text(
                            '$name ($code)',
                            overflow: TextOverflow.ellipsis,
                            style: const TextStyle(fontSize: 13),
                          ),
                        ),
                        if (hasLectures)
                          const Icon(
                            Icons.description_outlined,
                            color: blue,
                            size: 16,
                          ),
                      ],
                    ),
                  );
                }),
              ],
              onChanged: _sending
                  ? null
                  : (value) {
                      setState(() {
                        _courseCode = value == null || value.isEmpty
                            ? null
                            : value;
                      });
                    },
            ),

          const SizedBox(height: 10),

          Text(
            _courseCode == null
                ? 'The chatbot identifies the course '
                      'from your question.'
                : 'Questions will use the selected course. '
                      'Choose automatic detection to ask '
                      'about another course.',
            style: const TextStyle(color: muted, fontSize: 12, height: 1.5),
          ),
        ],
      ),
    );
  }

  // ==========================================
  // EMPTY CONVERSATION
  // ==========================================

  Widget _buildWelcome() {
    return Center(
      child: SingleChildScrollView(
        padding: const EdgeInsets.all(28),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Container(
              width: 84,
              height: 84,
              decoration: const BoxDecoration(
                color: Color(0xFFE2EBFA),
                shape: BoxShape.circle,
              ),
              child: const Icon(
                Icons.auto_awesome_outlined,
                color: blue,
                size: 38,
              ),
            ),
            const SizedBox(height: 22),
            const Text(
              'How can I help you today?',
              textAlign: TextAlign.center,
              style: TextStyle(
                color: navy,
                fontSize: 25,
                fontWeight: FontWeight.bold,
              ),
            ),
            const SizedBox(height: 12),
            ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 480),
              child: const Text(
                'Ask about your courses, prerequisites, '
                'credit hours or lecture materials '
                'in English or Arabic.',
                textAlign: TextAlign.center,
                style: TextStyle(color: muted, fontSize: 14, height: 1.6),
              ),
            ),
          ],
        ),
      ),
    );
  }

  // ==========================================
  // BACKEND REFERENCES
  // ==========================================

  Widget _buildSources(Map<String, dynamic> response) {
    final rawSources = response['sources'];

    if (rawSources is! List || rawSources.isEmpty) {
      return const SizedBox.shrink();
    }

    if (response['grounding_status'] == 'insufficient_evidence') {
      return const SizedBox.shrink();
    }

    final sources = rawSources.whereType<Map>().toList();

    if (sources.isEmpty) {
      return const SizedBox.shrink();
    }

    return Padding(
      padding: const EdgeInsets.only(top: 15),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Divider(color: border),
          const SizedBox(height: 5),
          const Text(
            'Lecture references',
            style: TextStyle(
              color: navy,
              fontSize: 12,
              fontWeight: FontWeight.bold,
            ),
          ),
          const SizedBox(height: 8),
          ...sources.map((source) {
            final path = source['source']?.toString() ?? 'Lecture material';

            final filename = path.split(RegExp(r'[/\\]')).last;

            final page = source['page'];

            return Container(
              margin: const EdgeInsets.only(bottom: 7),
              padding: const EdgeInsets.all(10),
              decoration: BoxDecoration(
                color: background,
                borderRadius: BorderRadius.circular(9),
              ),
              child: Row(
                children: [
                  const Icon(
                    Icons.picture_as_pdf_outlined,
                    color: blue,
                    size: 20,
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      filename,
                      style: const TextStyle(color: navy, fontSize: 12),
                    ),
                  ),
                  if (page != null)
                    Text(
                      'Page $page',
                      style: const TextStyle(color: muted, fontSize: 11),
                    ),
                ],
              ),
            );
          }),
        ],
      ),
    );
  }

  // ==========================================
  // CHAT MESSAGES
  // ==========================================

  Widget _buildMessage(_ChatMessage message) {
    final arabic = _isArabic(message.text);

    final response = message.response;

    final category = response?['category']?.toString();

    final courseName = response?['course_name']?.toString();

    final courseCode = response?['course_code']?.toString();

    final isLast = _messages.isNotEmpty && identical(_messages.last, message);

    return Padding(
      padding: const EdgeInsets.only(bottom: 18),
      child: Row(
        mainAxisAlignment: message.isUser
            ? MainAxisAlignment.end
            : MainAxisAlignment.start,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (!message.isUser) ...[
            const CircleAvatar(
              radius: 19,
              backgroundColor: Color(0xFFE2EBFA),
              child: Icon(Icons.smart_toy_outlined, color: blue, size: 21),
            ),
            const SizedBox(width: 10),
          ],

          Flexible(
            child: Container(
              constraints: const BoxConstraints(maxWidth: 760),
              padding: const EdgeInsets.all(17),
              decoration: BoxDecoration(
                color: message.isUser ? blue : Colors.white,
                borderRadius: BorderRadius.circular(17),
                border: Border.all(
                  color: message.isUser
                      ? blue
                      : message.isError
                      ? Colors.red.shade200
                      : border,
                ),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  if (!message.isUser) ...[
                    Text(
                      message.isError ? 'Unable to respond' : 'UniMate AI',
                      style: TextStyle(
                        color: message.isError ? Colors.red.shade700 : navy,
                        fontWeight: FontWeight.bold,
                        fontSize: 12,
                      ),
                    ),
                    const SizedBox(height: 8),
                  ],

                  if (courseName != null && courseName.isNotEmpty) ...[
                    Text(
                      courseCode == null
                          ? courseName
                          : '$courseName ($courseCode)',
                      style: const TextStyle(
                        color: blue,
                        fontSize: 12,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                    const SizedBox(height: 7),
                  ],

                  SelectableText(
                    message.text,
                    textDirection: arabic
                        ? TextDirection.rtl
                        : TextDirection.ltr,
                    textAlign: arabic ? TextAlign.right : TextAlign.left,
                    style: TextStyle(
                      color: message.isUser ? Colors.white : navy,
                      fontSize: 14,
                      height: 1.65,
                    ),
                  ),

                  if (category != null && category.isNotEmpty) ...[
                    const SizedBox(height: 12),
                    Text(
                      category,
                      style: const TextStyle(color: muted, fontSize: 11),
                    ),
                  ],

                  if (response != null) _buildSources(response),

                  if (message.isError && isLast && !_sending) ...[
                    const SizedBox(height: 10),
                    TextButton.icon(
                      onPressed: () => _send(retry: true),
                      icon: const Icon(Icons.refresh),
                      label: const Text('Try again'),
                    ),
                  ],
                ],
              ),
            ),
          ),

          if (message.isUser) ...[
            const SizedBox(width: 10),
            const CircleAvatar(
              radius: 19,
              backgroundColor: Color(0xFFE2EBFA),
              child: Icon(Icons.person_outline, color: blue, size: 21),
            ),
          ],
        ],
      ),
    );
  }

  // ==========================================
  // LOADING INDICATOR
  // ==========================================

  Widget _buildThinking() {
    return Padding(
      padding: const EdgeInsets.only(bottom: 15),
      child: Row(
        children: [
          const CircleAvatar(
            radius: 19,
            backgroundColor: Color(0xFFE2EBFA),
            child: Icon(Icons.smart_toy_outlined, color: blue, size: 21),
          ),
          const SizedBox(width: 10),
          Container(
            padding: const EdgeInsets.all(15),
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(14),
              border: Border.all(color: border),
            ),
            child: const Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                SizedBox(
                  width: 18,
                  height: 18,
                  child: CircularProgressIndicator(strokeWidth: 2, color: blue),
                ),
                SizedBox(width: 12),
                Text(
                  'UniMate is thinking...',
                  style: TextStyle(color: muted, fontSize: 13),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  // ==========================================
  // FREE-TEXT QUESTION INPUT
  // ==========================================

  Widget _buildComposer() {
    return _panel(
      child: Column(
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.center,
            children: [
              Expanded(
                child: TextField(
                  controller: _controller,
                  enabled: !_sending,
                  minLines: 1,
                  maxLines: 4,
                  maxLength: 1000,
                  textInputAction: TextInputAction.send,
                  onSubmitted: (_) {
                    _send();
                  },
                  decoration: const InputDecoration(
                    hintText: 'Ask your academic question...',
                    hintStyle: TextStyle(color: muted, fontSize: 14),
                    border: InputBorder.none,
                    counterText: '',
                    contentPadding: EdgeInsets.symmetric(
                      horizontal: 6,
                      vertical: 12,
                    ),
                  ),
                ),
              ),
              const SizedBox(width: 12),
              SizedBox(
                width: 48,
                height: 48,
                child: ElevatedButton(
                  onPressed: _sending ? null : () => _send(),
                  style: ElevatedButton.styleFrom(
                    backgroundColor: blue,
                    foregroundColor: Colors.white,
                    padding: EdgeInsets.zero,
                    elevation: 0,
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(13),
                    ),
                  ),
                  child: _sending
                      ? const SizedBox(
                          width: 20,
                          height: 20,
                          child: CircularProgressIndicator(
                            strokeWidth: 2,
                            color: Colors.white,
                          ),
                        )
                      : const Icon(Icons.send_rounded, size: 21),
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          const Text(
            'Powered by university academic records '
            'and available lecture materials.',
            textAlign: TextAlign.center,
            style: TextStyle(color: muted, fontSize: 11),
          ),
        ],
      ),
    );
  }

  // ==========================================
  // MAIN SCREEN
  // ==========================================

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: background,
      appBar: AppBar(
        backgroundColor: Colors.white,
        foregroundColor: navy,
        surfaceTintColor: Colors.white,
        elevation: 0,
        title: const Text(
          'AI Chatbot',
          style: TextStyle(fontWeight: FontWeight.bold),
        ),
      ),
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 1150),
            child: Padding(
              padding: const EdgeInsets.all(22),
              child: Column(
                children: [
                  _buildHeader(),
                  const SizedBox(height: 14),
                  _buildCourseSelector(),
                  const SizedBox(height: 12),

                  Expanded(
                    child: _messages.isEmpty
                        ? _buildWelcome()
                        : ListView.builder(
                            controller: _scrollController,
                            padding: const EdgeInsets.symmetric(vertical: 14),
                            itemCount: _messages.length + (_sending ? 1 : 0),
                            itemBuilder: (context, index) {
                              if (index == _messages.length) {
                                return _buildThinking();
                              }

                              return _buildMessage(_messages[index]);
                            },
                          ),
                  ),

                  const SizedBox(height: 10),
                  _buildComposer(),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
