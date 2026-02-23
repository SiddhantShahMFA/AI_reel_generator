def merge_intervals(intervals):
    """
    Merges overlapping or adjacent time intervals.
    Expects a list of tuples (start, end).
    """
    if not intervals:
        return []

    # Sort by start time
    intervals.sort(key=lambda x: x[0])
    
    merged = [intervals[0]]
    
    for current_start, current_end in intervals[1:]:
        last_start, last_end = merged[-1]
        
        if current_start <= last_end:  # Overlap or adjacent
            merged[-1] = (last_start, max(last_end, current_end))
        else:
            merged.append((current_start, current_end))
            
    return merged

def add_buffer(intervals, buffer_seconds=5, min_duration=0, max_duration=float('inf')):
    """
    Adds buffer time to each interval, respecting min/max duration constraints.
    """
    buffered_intervals = []
    
    for start, end in intervals:
        start_buffered = max(0, start - buffer_seconds)
        end_buffered = end + buffer_seconds
        
        # Ensure duration constraints (optional)
        duration = end_buffered - start_buffered
        if duration < min_duration:
            # Extend to min_duration centered if possible or just extend end
            diff = min_duration - duration
            start_buffered = max(0, start_buffered - diff / 2)
            end_buffered = end_buffered + diff / 2
            
        buffered_intervals.append((start_buffered, end_buffered))
        
    return buffered_intervals

def filter_timestamps(highlights, min_confidence=0.5):
    """
    Filters highlights based on confidence score.
    Expects a list of dictionaries with 'confidence' key.
    Returns a list of tuples (start, end).
    """
    filtered = []
    for h in highlights:
        # Check if confidence is high enough
        # 'score' or 'confidence' key depending on API response
        score = h.get('score', h.get('confidence', 0))
        if score >= min_confidence:
            start = h.get('start', 0)
            end = h.get('end', 0)
            filtered.append((start, end))
            
    return filtered
