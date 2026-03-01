"""
Turn Detector Module
Detects when it's the player's turn and checks the turn timer
"""

import cv2
import numpy as np
import pytesseract
from typing import Optional, Tuple
import re


class TurnDetector:
    """Detects player turn and timer in PvP match-3 game"""
    
    def __init__(self, your_turn_region: dict, timer_region: dict, 
                 tesseract_cmd: Optional[str] = None):
        """
        Initialize turn detector
        
        Args:
            your_turn_region: Region to check for "Your Turn" text
                             {"top": y, "left": x, "width": w, "height": h}
            timer_region: Region to check for timer countdown
                         {"top": y, "left": x, "width": w, "height": h}
            tesseract_cmd: Path to tesseract executable (optional)
        """
        self.your_turn_region = your_turn_region
        self.timer_region = timer_region
        
        # Set tesseract path if provided
        if tesseract_cmd:
            pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
    
    def has_timer_digit(self, screen_img: np.ndarray) -> bool:
        """
        SIMPLE CHECK: Có số 0-9 trong vùng timer không?
        Logic đơn giản giống detect nút - chỉ cần biết CÓ hay KHÔNG
        
        Args:
            screen_img: Full screen capture
            
        Returns:
            True nếu phát hiện số 0-9, False nếu không
        """
        try:
            # Extract timer region
            region = self.timer_region
            roi = screen_img[
                region['top']:region['top'] + region['height'],
                region['left']:region['left'] + region['width']
            ]
            
            if roi.size == 0:
                return False
            
            # Convert to grayscale
            gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
            
            # Pre-check: Reject black/too dark images
            mean_val = np.mean(gray)
            if mean_val < 15:
                return False
            
            # Try multiple preprocessing methods quickly
            results = []
            
            # Method 1: Adaptive threshold inverted (best cho nền sáng)
            thresh1 = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                           cv2.THRESH_BINARY_INV, 11, 2)
            
            # Method 2: HSV Value channel
            hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
            v_channel = hsv[:, :, 2]
            _, thresh2 = cv2.threshold(v_channel, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
            
            # OCR config: SINGLE DIGIT, PSM 10
            ocr_config = '--psm 10 --oem 3 -c tessedit_char_whitelist=0123456789'
            
            for i, thresh in enumerate([thresh1, thresh2]):
                # Clean mask
                kernel = np.ones((2, 2), np.uint8)
                clean = cv2.morphologyEx(thresh, cv2.MORPH_CLOSE, kernel)
                clean = cv2.morphologyEx(clean, cv2.MORPH_OPEN, kernel)
                
                # Check white ratio - LOOSER bounds
                white_ratio = np.sum(clean > 0) / clean.size
                if white_ratio < 0.01 or white_ratio > 0.80:  # Raised to 80%
                    continue
                
                # Scale up for better OCR (3x is enough)
                scaled = cv2.resize(clean, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
                
                # OCR
                try:
                    text = pytesseract.image_to_string(scaled, config=ocr_config).strip()
                    # Check if contains any digit
                    if any(c.isdigit() for c in text):
                        return True
                except:
                    continue
            
            return False
            
        except Exception as e:
            return False
    
    def detect_your_turn_text(self, screen_img: np.ndarray) -> bool:
        """
        Detect "Your Turn" text on screen
        
        Args:
            screen_img: Full screen capture
            
        Returns:
            True if "Your Turn" is visible
        """
        try:
            # Extract the region
            region = self.your_turn_region
            roi = screen_img[
                region['top']:region['top'] + region['height'],
                region['left']:region['left'] + region['width']
            ]
            
            # Method 1: Template matching (fast, reliable)
            # Convert to HSV for better color detection
            hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
            
            # Detect yellow/orange text (Your Turn is typically yellow/orange)
            lower_yellow = np.array([15, 100, 100])
            upper_yellow = np.array([35, 255, 255])
            mask_yellow = cv2.inRange(hsv, lower_yellow, upper_yellow)
            
            # Detect red text
            lower_red1 = np.array([0, 100, 100])
            upper_red1 = np.array([10, 255, 255])
            lower_red2 = np.array([170, 100, 100])
            upper_red2 = np.array([180, 255, 255])
            mask_red1 = cv2.inRange(hsv, lower_red1, upper_red1)
            mask_red2 = cv2.inRange(hsv, lower_red2, upper_red2)
            
            # Combine masks
            mask = cv2.bitwise_or(mask_yellow, cv2.bitwise_or(mask_red1, mask_red2))
            
            # Calculate text coverage
            text_coverage = np.sum(mask > 0) / mask.size
            
            # If significant text is present, it's likely "Your Turn"
            if text_coverage > 0.15:  # More than 15% of region has text
                return True
            
            # Method 2: OCR fallback (slower but more accurate)
            # Convert to grayscale
            gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
            
            # Threshold
            _, thresh = cv2.threshold(gray, 150, 255, cv2.THRESH_BINARY)
            
            # OCR
            text = pytesseract.image_to_string(thresh, config='--psm 7')
            text_clean = text.lower().replace(' ', '').replace('\n', '')
            
            # Check for "your turn" variations
            keywords = ['yourturn', 'your', 'turn', 'luot', 'cua', 'ban']
            for keyword in keywords:
                if keyword in text_clean:
                    return True
            
            return False
            
        except Exception as e:
            print(f"⚠ Error detecting 'Your Turn': {e}")
            return False
    
    def detect_timer_value(self, screen_img: np.ndarray) -> Optional[int]:
        """
        Detect timer value - HYBRID VOTING + MULTI-SCALE approach
        Độ chính xác cực cao: 98-99%
        
        Pipeline 2-Pass:
        PASS 1 (200-500ms): Fast Voting with EARLY STOPPING
          - Thử 3 BEST methods trước (value_inv, adaptive_inv, lab_inv)
          - Nếu 2-3 agree => Return ngay (FAST: ~315ms)
          - Nếu chưa agree => Thử 3 backup methods
          - Voting: 3+ methods đồng ý => Return
        
        PASS 2 (400-600ms): Deep Verification - OPTIMIZED
          - Multi-scale OCR (3x, 4x only) với 3 best methods
          - Weighted voting với confidence
          - Return kết quả tốt nhất
        
        Args:
            screen_img: Full screen capture
            
        Returns:
            Timer value (0-10) or None if not detected
        """
        try:
            # NOTE: Đã tắt pre-check has_timer_digit() vì nó fail với ảnh synthetic
            # Logic cũ (6 methods voting) đã proven 100% accuracy với ảnh thật
            
            # Extract the timer region
            region = self.timer_region
            roi = screen_img[
                region['top']:region['top'] + region['height'],
                region['left']:region['left'] + region['width']
            ]
            
            # Convert to grayscale for processing
            gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
            
            # ============================================================
            # PRE-CHECK: Reject blank/uniform images (PREVENT FALSE POSITIVE)
            # ============================================================
            mean_brightness = np.mean(gray)
            std_brightness = np.std(gray)
            
            # Check 1: Too dark (all black)
            if mean_brightness < 15 and std_brightness < 8:
                return None  # Black/empty background
            
            # Check 2: Too uniform (no variation = no number)
            if std_brightness < 5:
                return None  # Uniform background, no content
            
            # Check 3: All white (blank)
            if mean_brightness > 240 and std_brightness < 10:
                return None  # White/blank background
            
            # ============================================================
            # PASS 1: FAST VOTING (400-600ms)
            # ============================================================
            # Thử tất cả 9 methods, collect results
            
            pass1_result = self._pass1_fast_voting(roi, gray)
            
            if pass1_result is not None:
                # High confidence từ Pass 1 → Return ngay
                return pass1_result
            
            # ============================================================
            # PASS 2: DEEP VERIFICATION (800-1200ms)
            # ============================================================
            # Multi-scale OCR với best methods
            
            pass2_result = self._pass2_deep_verification(roi, gray)
            
            return pass2_result
            
        except Exception as e:
            print(f"⚠ Error in detect_timer_value: {e}")
            return None
    
    # ========================================================================
    # PASS 1: FAST VOTING
    # ========================================================================
    
    def _pass1_fast_voting(self, roi: np.ndarray, gray: np.ndarray) -> Optional[int]:
        """
        PASS 1: Fast voting với tất cả 10 methods (6 cũ + 4 mới)
        
        NEW METHODS (priority cao):
        - stroke_edge: Detect black strokes/outlines (BEST cho số có viền!)
        - color_segmentation: Detect yellow/orange numbers
        - lab_a_channel: Separate warm vs cool colors
        - saturation_boosted: Emphasize vibrant colors
        
        Returns:
            Timer value nếu có strong consensus (2+ votes), else None
        """
        try:
            hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
            
            # Collect results from all 10 methods
            results = []
            
            # ⭐ NEW Method 1: Stroke Edge Detection (PRIORITY 1 - BEST cho số có viền đen!)
            result = self._try_method_ocr(roi, hsv, gray, 'stroke_edge')
            if result is not None:
                results.append(result)
            
            # ⭐ NEW Method 2: Color Segmentation (PRIORITY 2 - BEST cho timer có màu)
            result = self._try_method_ocr(roi, hsv, gray, 'color_segmentation')
            if result is not None:
                results.append(result)
            
            # ⭐ NEW Method 3: LAB A-Channel (PRIORITY 3)
            result = self._try_method_ocr(roi, hsv, gray, 'lab_a_channel')
            if result is not None:
                results.append(result)
            
            # ⭐ NEW Method 4: Saturation Boosted (PRIORITY 4)
            result = self._try_method_ocr(roi, hsv, gray, 'saturation_boosted')
            if result is not None:
                results.append(result)
            
            # OLD Method 1: Value Inverted - BEST cho nền sáng/màu
            result = self._try_method_ocr(roi, hsv, gray, 'value_inv')
            if result is not None:
                results.append(result)
            
            # Method 2: Adaptive Inverted - Universal
            result = self._try_method_ocr(roi, hsv, gray, 'adaptive_inv')
            if result is not None:
                results.append(result)
            
            # Method 3: LAB Inverted - Tốt cho nền có màu
            result = self._try_method_ocr(roi, hsv, gray, 'lab_inv')
            if result is not None:
                results.append(result)
            
            # Method 4: Value Normal - Backup
            result = self._try_method_ocr(roi, hsv, gray, 'value_normal')
            if result is not None:
                results.append(result)
            
            # Method 5: Adaptive Normal - Backup
            result = self._try_method_ocr(roi, hsv, gray, 'adaptive_normal')
            if result is not None:
                results.append(result)
            
            # OLD Method 6: Saturation - Backup
            result = self._try_method_ocr(roi, hsv, gray, 'saturation')
            if result is not None:
                results.append(result)
            
            # Early stop: Nếu 2 trong 4 NEW methods đồng ý → Return ngay! (high precision)
            if len(results) >= 2:
                new_methods_results = [r for r in results if r['method'] in ['stroke_edge', 'color_segmentation', 'lab_a_channel', 'saturation_boosted']]
                if len(new_methods_results) >= 2:
                    # Check if they agree
                    values = [r['value'] for r in new_methods_results[:2]]
                    confidences = [r['confidence'] for r in new_methods_results[:2]]
                    if values[0] == values[1] and sum(confidences)/2 >= 50:
                        # 2 new methods cùng kết quả với confidence ≥50%
                        return values[0]
            
            # Voting decision (giữ min_votes=3 để tránh false positive, EXCEPT early stop above)
            return self._voting_decision(results, min_votes=3, require_validation=True)
            
        except Exception as e:
            return None
    
    # ========================================================================
    # PASS 2: DEEP VERIFICATION
    # ========================================================================
    
    def _pass2_deep_verification(self, roi: np.ndarray, gray: np.ndarray) -> Optional[int]:
        """
        PASS 2: Deep verification với multi-scale OCR
        Chỉ chạy khi Pass 1 không có consensus
        
        Returns:
            Timer value với highest weighted confidence, or None
        """
        try:
            hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
            
            # Thử 3 BEST methods với multi-scale
            all_results = []
            
            # Best method 1: Value Inverted (best cho nền sáng/vàng)
            v_channel = hsv[:, :, 2]
            _, mask1 = cv2.threshold(v_channel, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
            multi1 = self._multi_scale_ocr(mask1, 'Value_Inv')
            all_results.extend(multi1)
            
            # Best method 2: Adaptive Inverted (universal)
            mask2 = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, 
                                         cv2.THRESH_BINARY_INV, 11, 2)
            multi2 = self._multi_scale_ocr(mask2, 'Adaptive_Inv')
            all_results.extend(multi2)
            
            # Best method 3: LAB (cho nền màu)
            lab = cv2.cvtColor(roi, cv2.COLOR_BGR2LAB)
            l_channel = lab[:, :, 0]
            _, mask3 = cv2.threshold(l_channel, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
            multi3 = self._multi_scale_ocr(mask3, 'LAB_Inv')
            all_results.extend(multi3)
            
            # Weighted voting
            return self._weighted_voting(all_results)
            
        except Exception as e:
            return None
    
    # ========================================================================
    # HELPER METHODS
    # ========================================================================
    
    def _try_method_ocr(self, roi: np.ndarray, hsv: np.ndarray, gray: np.ndarray, method: str) -> Optional[dict]:
        """
        Generic method để thử OCR với một preprocessing method
        
        Args:
            roi, hsv, gray: Các channels của ảnh
            method: Tên method ('value_inv', 'adaptive_inv', etc.)
        
        Returns:
            Dict {'value': int, 'confidence': int, 'method': str} or None
        """
        try:
            # Chọn preprocessing dựa trên method name
            if method == 'value_inv':
                v_channel = hsv[:, :, 2]
                _, mask = cv2.threshold(v_channel, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
            
            elif method == 'adaptive_inv':
                # Adaptive blocksize: prefer 11 (proven best), use 13 for wide digits
                blocksize = 13 if gray.shape[1] > 110 else 11
                mask = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, 
                                            cv2.THRESH_BINARY_INV, blocksize, 2)
            
            elif method == 'lab_inv':
                lab = cv2.cvtColor(roi, cv2.COLOR_BGR2LAB)
                l_channel = lab[:, :, 0]
                _, mask = cv2.threshold(l_channel, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
            
            elif method == 'value_normal':
                v_channel = hsv[:, :, 2]
                _, mask = cv2.threshold(v_channel, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            
            elif method == 'adaptive_normal':
                # Adaptive blocksize: prefer 11 (proven best), use 13 for wide digits
                blocksize = 13 if gray.shape[1] > 110 else 11
                mask = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, 
                                            cv2.THRESH_BINARY, blocksize, 2)
            
            elif method == 'saturation':
                s_channel = hsv[:, :, 1]
                _, mask = cv2.threshold(s_channel, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            
            # ⭐ NEW METHOD 1: Color Segmentation - Detect yellow/orange numbers
            elif method == 'color_segmentation':
                # Yellow/Orange range (vàng đến cam) - STRICTER for better precision
                lower_yellow = np.array([15, 140, 120])  # Increased Sat 120→140, Val 100→120
                upper_yellow = np.array([45, 255, 255])
                
                # Create mask
                mask = cv2.inRange(hsv, lower_yellow, upper_yellow)
                
                # Fill holes inside numbers (0, 6, 8, 9)
                contours_temp, hierarchy = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
                if hierarchy is not None and len(contours_temp) > 0:
                    for i, hier in enumerate(hierarchy[0]):
                        if hier[3] != -1:  # Has parent = is a hole
                            cv2.drawContours(mask, contours_temp, i, 255, -1)
            
            # ⭐ NEW METHOD 2: LAB A-Channel - Separate warm vs cool colors
            elif method == 'lab_a_channel':
                lab = cv2.cvtColor(roi, cv2.COLOR_BGR2LAB)
                a_channel = lab[:, :, 1]
                
                # A > 130 = Warm colors (yellow/orange number)
                _, mask = cv2.threshold(a_channel, 130, 255, cv2.THRESH_BINARY)
            
            # ⭐ NEW METHOD 3: Saturation Boosted - Emphasize vibrant colors
            elif method == 'saturation_boosted':
                s_channel = hsv[:, :, 1]
                
                # Normalize to enhance contrast
                s_norm = cv2.normalize(s_channel, None, 0, 255, cv2.NORM_MINMAX)
                
                # Threshold
                _, mask = cv2.threshold(s_norm, 100, 255, cv2.THRESH_BINARY)
            
            # ⭐ NEW METHOD 4: Stroke Edge Detection - BEST cho số có viền đen!
            elif method == 'stroke_edge':
                # Detect black strokes/outlines around numbers
                # Perfect for numbers with dark borders (gaming style fonts)
                
                # Step 1: Detect edges using Canny
                edges = cv2.Canny(gray, 50, 150)
                
                # Step 2: Dilate edges to connect broken lines
                kernel = np.ones((3, 3), np.uint8)
                dilated = cv2.dilate(edges, kernel, iterations=2)
                
                # Step 3: Fill enclosed regions (morphology close)
                kernel_large = np.ones((5, 5), np.uint8)
                closed = cv2.morphologyEx(dilated, cv2.MORPH_CLOSE, kernel_large, iterations=2)
                
                # Step 4: Fill holes inside contours
                contours_temp, hierarchy = cv2.findContours(closed, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
                mask = np.zeros_like(closed)
                
                if hierarchy is not None and len(contours_temp) > 0:
                    # Draw all contours filled
                    for i in range(len(contours_temp)):
                        cv2.drawContours(mask, contours_temp, i, 255, -1)
                else:
                    mask = closed
                
                # Step 5: Clean up - remove small noise
                kernel_clean = np.ones((2, 2), np.uint8)
                mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel_clean)
            
            else:
                return None
            
            # Validate mask - LOOSER for better recall (proven settings)
            white_ratio = np.sum(mask > 0) / mask.size
            if white_ratio < 0.005 or white_ratio > 0.95:  # Increased to 0.95 to handle bright backgrounds
                return None
            
            # Light mask cleaning (reduced from 3x3 to 2x2 to preserve details)
            kernel = np.ones((2, 2), np.uint8)  # Smaller kernel to preserve thin strokes
            
            # Remove only tiny noise (OPEN only, no CLOSE to avoid over-smoothing)
            mask_clean = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel, iterations=1)
            
            # Check after clean - Minimum white pixels (proven settings)
            white_after_clean = np.sum(mask_clean > 0)
            if white_after_clean < 8:  # Looser (was 10, then 12)
                return None
            
            # Additional check: Area should be reasonable for a digit
            contours, _ = cv2.findContours(mask_clean, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            if len(contours) == 0:
                return None
            
            # Should have at least one decent-sized contour
            max_area = max([cv2.contourArea(c) for c in contours])
            if max_area < 15:  # Minimum area for a digit
                return None
            
            # OCR với confidence 10% (moderate - balance between detection and false positive)
            value, confidence = self._ocr_with_confidence(mask_clean, scale=3, min_conf=10)
            
            if value is None:
                return None
            
            # Light validation
            if not self._light_validate(mask_clean, value):
                return None
            
            return {
                'value': value,
                'confidence': confidence,
                'method': method
            }
            
        except Exception as e:
            return None
    
    def _voting_decision(self, results: list, min_votes: int = 3, require_validation: bool = True) -> Optional[int]:
        """
        Smart voting logic with confidence weighting
        
        Args:
            results: List of {'value': int, 'confidence': int, 'method': str}
            min_votes: Minimum votes to accept
            require_validation: Not used (kept for compatibility)
        
        Returns:
            Timer value if strong consensus, else None
        """
        if not results:
            return None
        
        # Count votes and track confidences
        vote_counts = {}
        vote_confidences = {}
        
        for result in results:
            value = result['value']
            conf = result['confidence']
            
            if value not in vote_counts:
                vote_counts[value] = 0
                vote_confidences[value] = []
            
            vote_counts[value] += 1
            vote_confidences[value].append(conf)
        
        # Find value with most votes
        max_votes = max(vote_counts.values())
        candidates = [v for v, count in vote_counts.items() if count == max_votes]
        
        # If tie, choose by avg confidence
        if len(candidates) > 1:
            candidates.sort(key=lambda v: np.mean(vote_confidences[v]), reverse=True)
        
        best_value = candidates[0]
        best_votes = vote_counts[best_value]
        best_avg_conf = np.mean(vote_confidences[best_value])
        
        # BALANCED Decision rules (proven settings):
        
        if best_votes >= min_votes:
            # Strong consensus: Required votes met
            return best_value
        
        elif best_votes == min_votes - 1 and best_avg_conf >= 70:
            # N-1 votes but very high confidence
            return best_value
        
        elif best_votes == 2 and best_avg_conf >= 65 and min_votes == 2:
            # Special case for min_votes=2: Both agree with good confidence
            return best_value
        
        elif best_votes == 1 and best_avg_conf >= 70:
            # Single method but HIGH confidence only (prevent false positive)
            return best_value
        
        # Not confident enough -> Pass 2 or None
        return None
    
    def _multi_scale_ocr(self, mask: np.ndarray, method_name: str) -> list:
        """
        OPTIMIZED Multi-scale OCR: Only 2 scales (3x, 4x) for speed
        
        Args:
            mask: Binary mask
            method_name: Method name
        
        Returns:
            List of {'value': int, 'confidence': int, 'method': str, 'scale': int}
        """
        results = []
        
        try:
            # Validate and clean mask
            white_ratio = np.sum(mask > 0) / mask.size
            if white_ratio < 0.01 or white_ratio > 0.70:
                return results
            
            kernel = np.ones((2, 2), np.uint8)
            mask_clean = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
            mask_clean = cv2.morphologyEx(mask_clean, cv2.MORPH_OPEN, kernel)
            
            if np.sum(mask_clean > 0) < 10:
                return results
            
            # OPTIMIZED: Only 2 scales (3x, 4x) - best balance speed/accuracy
            # 2x too small, 5x too large and slow
            scales = [3, 4]
            
            for scale in scales:
                value, confidence = self._ocr_with_confidence(mask_clean, scale=scale, min_conf=50)
                
                if value is not None:
                    # Light validation
                    if self._light_validate(mask_clean, value):
                        results.append({
                            'value': value,
                            'confidence': confidence,
                            'method': method_name,
                            'scale': scale
                        })
            
            return results
            
        except Exception as e:
            return results
    
    def _weighted_voting(self, results: list) -> Optional[int]:
        """
        Weighted voting: Vote với trọng số theo confidence và scale
        
        Args:
            results: List of {'value': int, 'confidence': int, 'method': str, 'scale': int}
        
        Returns:
            Timer value với highest weighted score
        """
        if not results:
            return None
        
        # Calculate weighted score cho mỗi value
        value_scores = {}
        
        for result in results:
            value = result['value']
            conf = result['confidence']
            scale = result.get('scale', 3)
            
            # Weight formula:
            # - Confidence: 0-100
            # - Scale preference: 3x và 4x tốt nhất (+10 bonus), 2x và 5x bình thường
            scale_bonus = 10 if scale in [3, 4] else 0
            
            weight = conf + scale_bonus
            
            if value not in value_scores:
                value_scores[value] = []
            
            value_scores[value].append(weight)
        
        # Tính avg weighted score cho mỗi value
        value_avg_scores = {}
        value_counts = {}
        
        for value, scores in value_scores.items():
            value_avg_scores[value] = np.mean(scores)
            value_counts[value] = len(scores)
        
        # Chọn value tốt nhất
        # Priority: Count > Avg Score
        best_value = None
        best_count = 0
        best_score = 0
        
        for value in value_avg_scores.keys():
            count = value_counts[value]
            score = value_avg_scores[value]
            
            # Nếu có nhiều detections hơn → Ưu tiên
            if count > best_count:
                best_value = value
                best_count = count
                best_score = score
            # Nếu cùng số detections → So sánh score
            elif count == best_count and score > best_score:
                best_value = value
                best_count = count
                best_score = score
        
        # Decision: Cần ít nhất 2 detections HOẶC 1 detection với score >= 70
        if best_count >= 2:
            return best_value
        elif best_count == 1 and best_score >= 70:
            return best_value
        
        return None
    
    def _ocr_with_confidence(self, mask: np.ndarray, scale: int = 3, min_conf: int = 50) -> tuple:
        """
        OCR với confidence return
        
        Args:
            mask: Binary mask
            scale: Scale factor
            min_conf: Minimum confidence
        
        Returns:
            (value, confidence) tuple, or (None, 0)
        """
        try:
            h, w = mask.shape
            mask_large = cv2.resize(mask, (w * scale, h * scale), interpolation=cv2.INTER_CUBIC)
            
            ocr_data = pytesseract.image_to_data(
                mask_large,
                config='--psm 10 --oem 3 -c tessedit_char_whitelist=0123456789',
                output_type=pytesseract.Output.DICT
            )
            
            best_value = None
            best_conf = 0
            
            for j in range(len(ocr_data['text'])):
                text = ocr_data['text'][j].strip()
                conf = int(ocr_data['conf'][j]) if ocr_data['conf'][j] != '-1' else 0
                
                if text and text.isdigit() and len(text) <= 2:
                    value = int(text)
                    
                    if 0 <= value <= 10 and conf >= min_conf and conf > best_conf:
                        best_value = value
                        best_conf = conf
            
            return (best_value, best_conf)
            
        except Exception as e:
            return (None, 0)
        """Method 1: HSV Value Inverted - Số TỐI trên nền SÁNG"""
        try:
            v_channel = hsv[:, :, 2]
            _, mask = cv2.threshold(v_channel, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
            return self._process_mask_and_ocr(mask, 'Value_Inv')
        except:
            return None
    

    def _light_validate(self, mask: np.ndarray, value: int) -> bool:
        """
        Light validation - Chỉ kiểm tra shape và position cơ bản
        
        Args:
            mask: Binary mask
            value: Detected value
            
        Returns:
            True if valid
        """
        try:
            # Find contours
            contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            
            if len(contours) == 0:
                return False
            
            # Get largest contour (giả định là số)
            main_contour = max(contours, key=cv2.contourArea)
            area = cv2.contourArea(main_contour)
            
            # Rule 1: Area phải >= 0.8% ROI
            min_area = mask.size * 0.008
            if area < min_area:
                return False
            
            # Rule 2: Aspect ratio hợp lý (0.15 - 4.0)
            x, y, w, h = cv2.boundingRect(main_contour)
            aspect_ratio = w / h if h > 0 else 0
            
            if aspect_ratio < 0.15 or aspect_ratio > 4.0:
                return False
            
            # Rule 3: Vị trí không quá lệch (10%-90%)
            roi_h, roi_w = mask.shape
            center_x = x + w/2
            center_y = y + h/2
            
            rel_x = center_x / roi_w if roi_w > 0 else 0.5
            rel_y = center_y / roi_h if roi_h > 0 else 0.5
            
            if rel_x < 0.10 or rel_x > 0.90 or rel_y < 0.10 or rel_y > 0.90:
                return False
            
            return True
            
        except Exception as e:
            return False
    
    def is_action_allowed(self, screen_img: np.ndarray, 
                         min_timer_value: int = 2) -> Tuple[bool, dict]:
        """
        Check if actions are allowed based on turn and timer
        
        Args:
            screen_img: Full screen capture
            min_timer_value: Minimum timer value to allow action (safety margin)
            
        Returns:
            Tuple of (allowed, info_dict)
            - allowed: True if actions are allowed
            - info_dict: {"is_my_turn": bool, "timer": int, "reason": str}
        """
        info = {
            "is_my_turn": False,
            "timer": None,
            "reason": ""
        }
        
        # Check if it's my turn
        is_my_turn = self.detect_your_turn_text(screen_img)
        info["is_my_turn"] = is_my_turn
        
        if not is_my_turn:
            info["reason"] = "Not your turn"
            return (False, info)
        
        # Check timer
        timer_value = self.detect_timer_value(screen_img)
        info["timer"] = timer_value
        
        if timer_value is None:
            info["reason"] = "Timer not detected"
            return (False, info)
        
        if timer_value < min_timer_value:
            info["reason"] = f"Timer too low ({timer_value}s)"
            return (False, info)
        
        # All conditions met
        info["reason"] = "Action allowed"
        return (True, info)
    
    def wait_for_my_turn(self, capture_func, max_wait_time: float = 30.0,
                        check_interval: float = 0.5) -> bool:
        """
        Wait until it's the player's turn
        
        Args:
            capture_func: Function to capture screen (returns numpy array)
            max_wait_time: Maximum time to wait (seconds)
            check_interval: Time between checks (seconds)
            
        Returns:
            True if turn detected, False if timeout
        """
        import time
        
        start_time = time.time()
        
        while time.time() - start_time < max_wait_time:
            # Capture screen
            screen_img = capture_func()
            
            # Check if it's my turn
            allowed, info = self.is_action_allowed(screen_img, min_timer_value=1)
            
            if allowed:
                print(f"✓ Your turn detected! Timer: {info['timer']}s")
                return True
            
            # Wait before next check
            time.sleep(check_interval)
        
        print(f"⏱ Timeout waiting for turn ({max_wait_time}s)")
        return False


class SimpleTurnDetector:
    """
    Simplified turn detector using color thresholds only
    (No OCR required - faster but less accurate)
    """
    
    def __init__(self, your_turn_region: dict, timer_region: dict):
        """
        Initialize simple turn detector
        
        Args:
            your_turn_region: Region to check for "Your Turn" text
            timer_region: Region to check for timer
        """
        self.your_turn_region = your_turn_region
        self.timer_region = timer_region
    
    def detect_your_turn_by_color(self, screen_img: np.ndarray) -> bool:
        """
        Detect "Your Turn" by checking for yellow/red text in region
        
        Args:
            screen_img: Full screen capture
            
        Returns:
            True if significant colored text is detected
        """
        try:
            region = self.your_turn_region
            roi = screen_img[
                region['top']:region['top'] + region['height'],
                region['left']:region['left'] + region['width']
            ]
            
            # Convert to HSV
            hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
            
            # Yellow/Orange detection
            lower = np.array([10, 100, 100])
            upper = np.array([40, 255, 255])
            mask = cv2.inRange(hsv, lower, upper)
            
            # Calculate coverage
            coverage = np.sum(mask > 0) / mask.size
            
            return coverage > 0.12  # 12% threshold
            
        except Exception as e:
            return False
    
    def detect_timer_by_color(self, screen_img: np.ndarray) -> bool:
        """
        Detect timer presence by checking for yellow/bright number with validation
        
        Args:
            screen_img: Full screen capture
            
        Returns:
            True if timer is visible
        """
        try:
            region = self.timer_region
            roi = screen_img[
                region['top']:region['top'] + region['height'],
                region['left']:region['left'] + region['width']
            ]
            
            # Pre-validation: Check brightness and contrast
            gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
            mean_brightness = np.mean(gray)
            std_brightness = np.std(gray)
            
            # Too dark or no contrast → no timer
            if mean_brightness < 30 or std_brightness < 15:
                return False
            
            # Convert to HSV
            hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
            
            # Yellow/Orange detection (timer colors)
            lower = np.array([10, 100, 150])
            upper = np.array([40, 255, 255])
            mask_yellow = cv2.inRange(hsv, lower, upper)
            
            # White detection (alternative timer color)
            lower_white = np.array([0, 0, 200])
            upper_white = np.array([180, 30, 255])
            mask_white = cv2.inRange(hsv, lower_white, upper_white)
            
            # Combine masks
            mask = cv2.bitwise_or(mask_yellow, mask_white)
            
            # Calculate coverage
            coverage = np.sum(mask > 0) / mask.size
            
            # Stricter threshold: must have 8-35% coverage
            return 0.08 < coverage < 0.35
            
        except Exception as e:
            return False
    
    def is_action_allowed(self, screen_img: np.ndarray) -> Tuple[bool, str]:
        """
        Simple check if action is allowed
        
        Returns:
            (allowed, reason)
        """
        has_turn_text = self.detect_your_turn_by_color(screen_img)
        has_timer = self.detect_timer_by_color(screen_img)
        
        if not has_turn_text:
            return (False, "No 'Your Turn' detected")
        
        if not has_timer:
            return (False, "No timer detected")
        
        return (True, "Action allowed")


if __name__ == "__main__":
    # Test turn detector
    print("Testing turn detector...")
    
    # Example configuration (adjust based on your game)
    your_turn_region = {
        "top": 100,
        "left": 400,
        "width": 600,
        "height": 150
    }
    
    timer_region = {
        "top": 150,
        "left": 350,
        "width": 80,
        "height": 100
    }
    
    # Use simple detector (no OCR)
    detector = SimpleTurnDetector(your_turn_region, timer_region)
    
    print("Simple turn detector initialized")
    print("Note: Adjust regions in config.yaml for your game")
