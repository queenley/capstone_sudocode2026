// HandoffBrief.escalation_reason (data/btc/schemas/handoff_brief.schema.json), in words.
const REASON: Record<string, string> = {
  cau_hoi_y_te: "Câu hỏi y tế",
  ngoai_pham_vi_tai_lieu: "Ngoài phạm vi tài liệu",
  khach_yeu_cau_gap_nguoi: "Khách muốn gặp nhân viên",
  khieu_nai_nghiem_trong: "Khiếu nại nghiêm trọng",
  loi_he_thong: "Lỗi hệ thống",
  khach_mat_kien_nhan: "Khách mất kiên nhẫn",
  khac: "Lý do khác",
};

/** The agent stores an assistant's own handoff as "The assistant handed over: <its words>" (harness._reason_label). */
const HANDED_OVER = "The assistant handed over: ";

export function reasonLabel(reason: string) {
  if (REASON[reason]) return REASON[reason];
  if (reason.startsWith(HANDED_OVER)) {
    const words = reason.slice(HANDED_OVER.length).trim();
    return REASON[words] || words.charAt(0).toUpperCase() + words.slice(1);
  }
  return reason;
}
