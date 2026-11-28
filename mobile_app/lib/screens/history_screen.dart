import 'package:flutter/material.dart';

import '../models/call_transcript.dart';
import '../services/call_history_service.dart';

class HistoryScreen extends StatefulWidget {
  const HistoryScreen({super.key, this.historyService, this.refresh});

  final CallHistoryService? historyService;

  /// When notified, the list reloads (e.g. a call log record was written).
  final Listenable? refresh;

  @override
  State<HistoryScreen> createState() => _HistoryScreenState();
}

class _HistoryScreenState extends State<HistoryScreen> {
  late final CallHistoryService _historyService;
  List<CallTranscript> _transcripts = [];
  Object? _loadError;
  bool _isLoading = true;

  @override
  void initState() {
    super.initState();
    _historyService = widget.historyService ?? CallHistoryService();
    widget.refresh?.addListener(_onRefresh);
    _loadHistory();
  }

  @override
  void dispose() {
    widget.refresh?.removeListener(_onRefresh);
    super.dispose();
  }

  void _onRefresh() {
    if (mounted) _loadHistory();
  }

  Future<void> _loadHistory() async {
    setState(() {
      _isLoading = true;
      _loadError = null;
    });
    try {
      final transcripts = await _historyService.loadTranscripts();
      if (!mounted) return;
      setState(() {
        _transcripts = transcripts;
        _isLoading = false;
      });
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _loadError = error;
        _isLoading = false;
      });
    }
  }

  Future<void> _openEditor({CallTranscript? transcript}) async {
    final result = await showDialog<CallTranscript>(
      context: context,
      builder: (_) => _TranscriptEditorDialog(
        transcript: transcript,
        usesRemoteRepository: _historyService.usesRemoteRepository,
      ),
    );

    if (result == null || !mounted) return;
    try {
      await _historyService.saveTranscript(result);
      await _loadHistory();
    } catch (error) {
      _showError('Could not save transcript: $error');
    }
  }

  Future<void> _showDetails(CallTranscript transcript) async {
    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (context) => SafeArea(
        child: FractionallySizedBox(
          heightFactor: 0.9,
          child: Padding(
            padding: const EdgeInsets.fromLTRB(20, 8, 20, 20),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        transcript.contactName ??
                            transcript.phoneNumber ??
                            (transcript.isCallLog
                                ? 'Unknown number'
                                : 'Transcript details'),
                        style: Theme.of(context).textTheme.titleLarge,
                      ),
                    ),
                    if (!transcript.isCallLog)
                      IconButton(
                        key: Key('editTranscript-${transcript.id}'),
                        tooltip:
                            _historyService.usesRemoteRepository &&
                                !transcript.isManualEntry
                            ? 'Create local manual copy'
                            : 'Edit transcript',
                        onPressed: () {
                          Navigator.pop(context);
                          _openEditor(transcript: transcript);
                        },
                        icon: const Icon(Icons.edit_outlined),
                      ),
                    IconButton(
                      key: Key('deleteTranscript-${transcript.id}'),
                      tooltip: transcript.isCallLog
                          ? 'Delete call record'
                          : 'Delete transcript',
                      onPressed: () async {
                        Navigator.pop(context);
                        await _confirmDelete(transcript);
                      },
                      icon: const Icon(Icons.delete_outline),
                    ),
                  ],
                ),
                Text(
                  _formatDate(transcript.createdAt),
                  style: Theme.of(context).textTheme.bodySmall,
                ),
                const SizedBox(height: 4),
                Text(_sourceStatus(transcript)),
                if (transcript.phoneNumber != null &&
                    !transcript.isCallLog) ...[
                  const SizedBox(height: 4),
                  SelectableText(transcript.phoneNumber!),
                ],
                const Divider(height: 24),
                if (transcript.isCallLog)
                  Expanded(
                    child: SingleChildScrollView(
                      child: _CallLogDetails(
                        transcript: transcript,
                        durationLabel: _durationLabel(transcript),
                      ),
                    ),
                  )
                else
                  Expanded(
                    child: SingleChildScrollView(
                      child: SelectableText(
                        transcript.transcript,
                        key: const Key('transcriptDetailsText'),
                      ),
                    ),
                  ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Future<void> _confirmDelete(CallTranscript transcript) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(
          transcript.isCallLog ? 'Delete call record?' : 'Delete transcript?',
        ),
        content: Text(
          'This ${transcript.isCallLog ? 'call record' : 'transcript'} will be removed from '
          '${_historyService.usesRemoteRepository && !transcript.isLocalOnly ? 'the configured server' : 'this device'}.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            key: const Key('confirmDeleteTranscriptButton'),
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Delete'),
          ),
        ],
      ),
    );
    if (confirmed != true) return;

    try {
      await _historyService.deleteTranscript(transcript.id);
      await _loadHistory();
    } catch (error) {
      _showError('Could not delete transcript: $error');
    }
  }

  Future<void> _confirmClearHistory() async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Clear all history?'),
        content: Text(
          _historyService.usesRemoteRepository
              ? 'Server sessions will be deleted and manually entered records '
                    'will be removed from this device. This cannot be undone.'
              : 'All saved transcripts will be removed from this device. '
                    'This cannot be undone.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            key: const Key('confirmClearHistoryButton'),
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Clear all'),
          ),
        ],
      ),
    );
    if (confirmed != true) return;
    try {
      await _historyService.clearHistory();
      await _loadHistory();
    } catch (error) {
      _showError('Could not clear transcript history: $error');
    }
  }

  void _showError(String message) {
    if (!mounted) return;
    ScaffoldMessenger.of(
      context,
    ).showSnackBar(SnackBar(content: Text(message)));
  }

  String _formatDate(DateTime date) {
    final local = date.toLocal();
    final month = local.month.toString().padLeft(2, '0');
    final day = local.day.toString().padLeft(2, '0');
    final hour = (local.hour % 12 == 0 ? 12 : local.hour % 12)
        .toString()
        .padLeft(2, '0');
    final minute = local.minute.toString().padLeft(2, '0');
    final period = local.hour < 12 ? 'AM' : 'PM';
    return '$month/$day/${local.year} · $hour:$minute $period';
  }

  String _sourceStatus(CallTranscript transcript) {
    if (transcript.isCallLog) {
      return 'Call log · ${_callOutcomeLabel(transcript)}';
    }
    final source = transcript.source?.toLowerCase();
    final sourceLabel = switch (source) {
      'manual' || null => 'Manual entry',
      'recorded_audio' => 'Recorded audio',
      'in_app_microphone' => 'In-app microphone',
      'bluetooth_hfp' => 'Bluetooth HFP',
      _ =>
        _historyService.usesRemoteRepository
            ? 'Server history'
            : 'Saved locally',
    };
    final normalizedStatus = transcript.status?.trim();
    final status = normalizedStatus == null || normalizedStatus.isEmpty
        ? null
        : normalizedStatus == 'manual_entry'
        ? 'manually entered'
        : normalizedStatus.replaceAll('_', ' ');
    return '$sourceLabel${status == null ? '' : ' · ${status[0].toUpperCase()}${status.substring(1)}'}';
  }

  String? _durationLabel(CallTranscript transcript) {
    final seconds = transcript.durationSeconds;
    if (seconds == null) return null;
    final minutes = seconds ~/ 60;
    final rest = (seconds % 60).toString().padLeft(2, '0');
    return minutes == 0 ? '${seconds}s' : '${minutes}m ${rest}s';
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(
      appBar: AppBar(
        title: const Text('Call history'),
        actions: [
          if (_transcripts.isNotEmpty)
            IconButton(
              key: const Key('clearHistoryButton'),
              tooltip: 'Clear all history',
              onPressed: _confirmClearHistory,
              icon: const Icon(Icons.delete_sweep_outlined),
            ),
        ],
      ),
      floatingActionButton: FloatingActionButton.extended(
        key: const Key('addTranscriptButton'),
        onPressed: () => _openEditor(),
        icon: const Icon(Icons.add),
        label: const Text('Add transcript'),
      ),
      body: SafeArea(
        child: Column(
          children: [
            Container(
              width: double.infinity,
              margin: const EdgeInsets.fromLTRB(16, 8, 16, 12),
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: theme.colorScheme.secondaryContainer,
                borderRadius: BorderRadius.circular(12),
              ),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Icon(
                    Icons.lock_outline,
                    color: theme.colorScheme.onSecondaryContainer,
                    semanticLabel: _historyService.usesRemoteRepository
                        ? 'Authenticated server history note'
                        : 'Local storage privacy note',
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      _historyService.usesRemoteRepository
                          ? 'Using the explicitly configured authenticated '
                                'call-history repository. Recorded call sessions '
                                'are sent to its server; manual entries and '
                                'phone call-log entries remain on this device. '
                                'Call audio is not transcribed.'
                          : 'Transcripts and call-log entries (number, time, '
                                'duration) are stored locally on this device in '
                                'app preferences and are not sent over the '
                                'network. Call audio is not recorded or '
                                'transcribed. Shared storage is not encrypted.',
                      style: theme.textTheme.bodySmall?.copyWith(
                        color: theme.colorScheme.onSecondaryContainer,
                      ),
                    ),
                  ),
                ],
              ),
            ),
            Expanded(child: _buildContent(theme)),
          ],
        ),
      ),
    );
  }

  Widget _buildContent(ThemeData theme) {
    if (_isLoading) {
      return const Center(child: CircularProgressIndicator());
    }
    if (_loadError != null) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.warning_amber_outlined, size: 40),
              const SizedBox(height: 12),
              const Text(
                'History could not be loaded. Your saved data was not changed.',
                textAlign: TextAlign.center,
              ),
              const SizedBox(height: 8),
              Text(
                '$_loadError',
                textAlign: TextAlign.center,
                style: theme.textTheme.bodySmall,
              ),
              TextButton(
                onPressed: _loadHistory,
                child: const Text('Try again'),
              ),
            ],
          ),
        ),
      );
    }
    if (_transcripts.isEmpty) {
      return Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(28, 16, 28, 96),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(
                Icons.description_outlined,
                size: 64,
                color: theme.colorScheme.primary,
                semanticLabel: 'No transcripts yet',
              ),
              const SizedBox(height: 16),
              Text(
                'No transcripts yet',
                style: theme.textTheme.headlineSmall,
                textAlign: TextAlign.center,
              ),
              const SizedBox(height: 8),
              Text(
                _historyService.usesRemoteRepository
                    ? 'Call transcription is not connected yet. You can manually '
                          'add or paste a local manual entry. Calls placed or '
                          'received through EchoAgent appear here as call-log '
                          'entries without a transcript.'
                    : 'Call transcription is not connected yet. You can manually '
                          'add or paste a transcript to keep a local record here. '
                          'Calls placed or received through EchoAgent appear here '
                          'as call-log entries without a transcript.',
                textAlign: TextAlign.center,
                style: theme.textTheme.bodyLarge,
              ),
              const SizedBox(height: 20),
              FilledButton.icon(
                key: const Key('emptyAddTranscriptButton'),
                onPressed: () => _openEditor(),
                icon: const Icon(Icons.add),
                label: const Text('Add transcript manually'),
              ),
            ],
          ),
        ),
      );
    }

    return ListView.separated(
      padding: const EdgeInsets.fromLTRB(16, 4, 16, 96),
      itemCount: _transcripts.length,
      separatorBuilder: (context, index) => const SizedBox(height: 8),
      itemBuilder: (context, index) {
        final transcript = _transcripts[index];
        if (transcript.isCallLog) return _buildCallLogTile(theme, transcript);
        final title =
            transcript.contactName ?? transcript.phoneNumber ?? 'Untitled call';
        return Card(
          clipBehavior: Clip.antiAlias,
          child: ListTile(
            key: Key('transcriptTile-${transcript.id}'),
            onTap: () => _showDetails(transcript),
            leading: const CircleAvatar(child: Icon(Icons.call_outlined)),
            title: Text(title, maxLines: 1, overflow: TextOverflow.ellipsis),
            subtitle: Padding(
              padding: const EdgeInsets.only(top: 4),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(_formatDate(transcript.createdAt)),
                  const SizedBox(height: 4),
                  Text(
                    _sourceStatus(transcript),
                    style: theme.textTheme.bodySmall,
                  ),
                  const SizedBox(height: 4),
                  Text(
                    transcript.transcript,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                  ),
                ],
              ),
            ),
            isThreeLine: true,
            trailing: const Icon(Icons.chevron_right),
          ),
        );
      },
    );
  }

  Widget _buildCallLogTile(ThemeData theme, CallTranscript transcript) {
    final number = transcript.phoneNumber;
    final title =
        transcript.contactName ??
        (number == null ? 'Unknown number' : maskPhoneNumber(number));
    final duration = _durationLabel(transcript);
    final color = _callIsProblem(transcript)
        ? theme.colorScheme.error
        : theme.colorScheme.primary;
    return Card(
      clipBehavior: Clip.antiAlias,
      child: ListTile(
        key: Key('transcriptTile-${transcript.id}'),
        onTap: () => _showDetails(transcript),
        leading: CircleAvatar(
          backgroundColor: color.withValues(alpha: 0.15),
          child: Icon(
            _callIcon(transcript),
            color: color,
            semanticLabel: _callOutcomeLabel(transcript),
          ),
        ),
        title: Text(title, maxLines: 1, overflow: TextOverflow.ellipsis),
        subtitle: Padding(
          padding: const EdgeInsets.only(top: 4),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(_formatDate(transcript.createdAt)),
              const SizedBox(height: 4),
              Text(
                duration == null
                    ? _callOutcomeLabel(transcript)
                    : '${_callOutcomeLabel(transcript)} · $duration',
                style: theme.textTheme.bodySmall?.copyWith(color: color),
              ),
              const SizedBox(height: 4),
              Text(
                'Call log only · audio not transcribed',
                style: theme.textTheme.bodySmall,
              ),
            ],
          ),
        ),
        isThreeLine: true,
        trailing: const Icon(Icons.chevron_right),
      ),
    );
  }
}

bool _callIsProblem(CallTranscript transcript) =>
    const {'missed', 'rejected', 'failed', 'busy'}.contains(transcript.status);

String _callOutcomeLabel(CallTranscript transcript) {
  final incoming = transcript.direction == 'incoming';
  switch (transcript.status) {
    case 'missed':
      return 'Missed call';
    case 'rejected':
      return incoming ? 'Declined call' : 'Rejected call';
    case 'busy':
      return 'Busy';
    case 'failed':
      return 'Call failed';
    case 'cancelled':
      return 'Cancelled call';
    case 'no_answer':
      return 'No answer';
    case 'completed':
      return incoming ? 'Incoming call' : 'Outgoing call';
    default:
      return incoming ? 'Incoming call' : 'Outgoing call';
  }
}

IconData _callIcon(CallTranscript transcript) {
  final incoming = transcript.direction == 'incoming';
  switch (transcript.status) {
    case 'missed':
      return Icons.call_missed;
    case 'rejected':
      return Icons.call_end;
    case 'no_answer':
    case 'cancelled':
    case 'busy':
    case 'failed':
      return incoming ? Icons.call_missed : Icons.call_missed_outgoing;
    default:
      return incoming ? Icons.call_received : Icons.call_made;
  }
}

class _CallLogDetails extends StatelessWidget {
  const _CallLogDetails({
    required this.transcript,
    required this.durationLabel,
  });

  final CallTranscript transcript;
  final String? durationLabel;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final number = transcript.phoneNumber;
    final direction = transcript.direction == 'incoming'
        ? 'Incoming'
        : 'Outgoing';
    return Column(
      key: const Key('callLogDetails'),
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text('Direction: $direction'),
        const SizedBox(height: 4),
        if (number != null) SelectableText('Number: $number'),
        const SizedBox(height: 4),
        Text('Duration: ${durationLabel ?? 'Not connected'}'),
        const SizedBox(height: 16),
        Container(
          padding: const EdgeInsets.all(12),
          decoration: BoxDecoration(
            color: theme.colorScheme.secondaryContainer,
            borderRadius: BorderRadius.circular(12),
          ),
          child: Text(
            'Call audio is not recorded or transcribed. This entry only '
            'records that the call happened and stays on this device.',
            key: const Key('callLogNoTranscriptNote'),
            style: theme.textTheme.bodyMedium?.copyWith(
              color: theme.colorScheme.onSecondaryContainer,
            ),
          ),
        ),
      ],
    );
  }
}

class _TranscriptEditorDialog extends StatefulWidget {
  const _TranscriptEditorDialog({
    this.transcript,
    required this.usesRemoteRepository,
  });

  final CallTranscript? transcript;
  final bool usesRemoteRepository;

  @override
  State<_TranscriptEditorDialog> createState() =>
      _TranscriptEditorDialogState();
}

class _TranscriptEditorDialogState extends State<_TranscriptEditorDialog> {
  late final TextEditingController _nameController;
  late final TextEditingController _phoneController;
  late final TextEditingController _textController;
  final _formKey = GlobalKey<FormState>();

  @override
  void initState() {
    super.initState();
    _nameController = TextEditingController(
      text: widget.transcript?.contactName ?? '',
    );
    _phoneController = TextEditingController(
      text: widget.transcript?.phoneNumber ?? '',
    );
    _textController = TextEditingController(
      text: widget.transcript?.transcript ?? '',
    );
  }

  @override
  void dispose() {
    _nameController.dispose();
    _phoneController.dispose();
    _textController.dispose();
    super.dispose();
  }

  String? _optionalValue(String value) {
    final trimmed = value.trim();
    return trimmed.isEmpty ? null : trimmed;
  }

  @override
  Widget build(BuildContext context) {
    final transcript = widget.transcript;
    final createsManualCopy =
        widget.usesRemoteRepository &&
        transcript != null &&
        !transcript.isManualEntry;
    return AlertDialog(
      title: Text(
        createsManualCopy
            ? 'Create local manual copy'
            : transcript == null
            ? 'Add transcript'
            : 'Edit transcript',
      ),
      content: SizedBox(
        width: 520,
        child: Form(
          key: _formKey,
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextFormField(
                  key: const Key('contactNameField'),
                  controller: _nameController,
                  textCapitalization: TextCapitalization.words,
                  decoration: const InputDecoration(
                    labelText: 'Contact name (optional)',
                  ),
                ),
                TextFormField(
                  key: const Key('phoneNumberField'),
                  controller: _phoneController,
                  keyboardType: TextInputType.phone,
                  decoration: const InputDecoration(
                    labelText: 'Phone number (optional)',
                  ),
                ),
                const SizedBox(height: 12),
                TextFormField(
                  key: const Key('transcriptField'),
                  controller: _textController,
                  minLines: 5,
                  maxLines: 10,
                  textCapitalization: TextCapitalization.sentences,
                  decoration: const InputDecoration(
                    labelText: 'Transcript',
                    hintText: 'Paste or type transcript text',
                    alignLabelWithHint: true,
                    border: OutlineInputBorder(),
                  ),
                  validator: (value) => value == null || value.trim().isEmpty
                      ? 'Enter transcript text'
                      : null,
                ),
                const SizedBox(height: 8),
                Text(
                  widget.usesRemoteRepository
                      ? createsManualCopy
                            ? 'Server transcripts cannot be edited in place. '
                                  'Saving creates a separate local manual copy.'
                            : 'Transcription is not connected yet. Add or paste text '
                                  'manually. This will remain a local manual entry; '
                                  'only supported recorded-call sessions sync to the server.'
                      : 'Transcription is not connected yet. Add or paste text '
                            'manually. This transcript stays on this device.',
                  style: Theme.of(context).textTheme.bodySmall,
                ),
              ],
            ),
          ),
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context),
          child: const Text('Cancel'),
        ),
        FilledButton(
          key: const Key('saveTranscriptButton'),
          onPressed: () {
            if (!_formKey.currentState!.validate()) return;
            Navigator.pop(
              context,
              CallTranscript(
                id:
                    (createsManualCopy ? null : transcript?.id) ??
                    DateTime.now().microsecondsSinceEpoch.toString(),
                createdAt: createsManualCopy
                    ? DateTime.now()
                    : transcript?.createdAt ?? DateTime.now(),
                contactName: _optionalValue(_nameController.text),
                phoneNumber: _optionalValue(_phoneController.text),
                transcript: _textController.text.trim(),
              ),
            );
          },
          child: const Text('Save'),
        ),
      ],
    );
  }
}
