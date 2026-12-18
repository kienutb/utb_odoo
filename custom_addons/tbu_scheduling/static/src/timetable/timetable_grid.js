import { Component, onWillStart, proxy, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { ControlPanel } from "@web/search/control_panel/control_panel";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

const STATE_LABELS = {
    draft: "Nháp",
    open: "Mở đăng ký",
    locked: "Đã chốt",
    closed: "Kết thúc",
    cancelled: "Đã hủy",
};

const SESSION_LABELS = {
    morning: "Sáng",
    afternoon: "Chiều",
    evening: "Tối",
};

/**
 * Parse a strictly positive integer ID. Returns false for empty, boolean,
 * or Safe-Label string keys such as "room:A101" / "lecturer:Nguyen Van A".
 */
function parsePositiveInt(value) {
    if (value === false || value === null || value === undefined || value === "") {
        return false;
    }
    if (typeof value === "boolean") {
        return false;
    }
    const str = String(value).trim();
    if (!/^\d+$/.test(str)) {
        return false;
    }
    const parsed = Number.parseInt(str, 10);
    return parsed > 0 ? parsed : false;
}

/**
 * Shift a YYYY-MM-DD date string by deltaDays using UTC to avoid DST issues.
 */
function shiftDateString(dateStr, deltaDays) {
    if (!dateStr || !/^\d{4}-\d{2}-\d{2}$/.test(dateStr)) {
        return false;
    }
    const [year, month, day] = dateStr.split("-").map((part) => Number.parseInt(part, 10));
    const dt = new Date(Date.UTC(year, month - 1, day + deltaDays));
    const yyyy = dt.getUTCFullYear();
    const mm = String(dt.getUTCMonth() + 1).padStart(2, "0");
    const dd = String(dt.getUTCDate()).padStart(2, "0");
    return `${yyyy}-${mm}-${dd}`;
}

function formatDateVN(dateStr) {
    if (!dateStr || !/^\d{4}-\d{2}-\d{2}$/.test(dateStr)) {
        return "";
    }
    const [year, month, day] = dateStr.split("-");
    return `${day}/${month}/${year}`;
}

/**
 * Build a column-aligned timetable matrix (rows = slots, columns = weekdays)
 * using merged overlap clusters per day column so multi-period entries render
 * with exact rowspan and overlapping entries never misalign columns.
 */
function buildMatrixRows(entries, slots, weekdays) {
    const slotCount = slots.length;
    if (!slotCount || !weekdays.length) {
        return [];
    }

    const dayColumns = {};
    for (const day of weekdays) {
        const dayKey = String(day.value);
        const dayEntries = entries.filter((entry) => String(entry.day_of_week) === dayKey);
        const spans = [];

        for (const entry of dayEntries) {
            let firstIdx = -1;
            let lastIdx = -1;
            for (let i = 0; i < slotCount; i++) {
                const slot = slots[i];
                if (slot.start_minute < entry.end_minute && slot.end_minute > entry.start_minute) {
                    if (firstIdx === -1) {
                        firstIdx = i;
                    }
                    lastIdx = i;
                }
            }
            if (firstIdx === -1) {
                // Fallback: snap to closest slot by start_minute so no entry is dropped.
                let closestIdx = 0;
                let bestDiff = Infinity;
                for (let i = 0; i < slotCount; i++) {
                    const diff = Math.abs(slots[i].start_minute - entry.start_minute);
                    if (diff < bestDiff) {
                        bestDiff = diff;
                        closestIdx = i;
                    }
                }
                firstIdx = closestIdx;
                lastIdx = closestIdx;
            }
            spans.push({ firstIdx, lastIdx, entry });
        }

        spans.sort(
            (a, b) =>
                a.firstIdx - b.firstIdx ||
                b.lastIdx - a.lastIdx ||
                a.entry.start_minute - b.entry.start_minute ||
                (a.entry.course_code || "").localeCompare(b.entry.course_code || "")
        );

        // Merge overlapping slot ranges into clusters with exact rowspan coverage.
        const clusters = [];
        for (const span of spans) {
            const prev = clusters[clusters.length - 1];
            if (prev && span.firstIdx <= prev.lastIdx) {
                prev.lastIdx = Math.max(prev.lastIdx, span.lastIdx);
                prev.entries.push(span.entry);
            } else {
                clusters.push({
                    firstIdx: span.firstIdx,
                    lastIdx: span.lastIdx,
                    entries: [span.entry],
                });
            }
        }

        const startMap = new Map();
        const coveredSet = new Set();
        for (const cluster of clusters) {
            startMap.set(cluster.firstIdx, {
                rowspan: cluster.lastIdx - cluster.firstIdx + 1,
                entries: cluster.entries,
            });
            for (let i = cluster.firstIdx + 1; i <= cluster.lastIdx; i++) {
                coveredSet.add(i);
            }
        }
        dayColumns[dayKey] = { startMap, coveredSet };
    }

    return slots.map((slot, rowIdx) => {
        const prevSlot = rowIdx > 0 ? slots[rowIdx - 1] : null;
        const isNewSession = Boolean(prevSlot && prevSlot.session !== slot.session);
        const cells = [];
        for (const day of weekdays) {
            const dayKey = String(day.value);
            const col = dayColumns[dayKey];
            if (col.coveredSet.has(rowIdx)) {
                continue;
            }
            const cluster = col.startMap.get(rowIdx);
            cells.push({
                dayValue: dayKey,
                rowspan: cluster ? cluster.rowspan : 1,
                entries: cluster ? cluster.entries : [],
            });
        }
        return {
            key: `${slot.id}-${rowIdx}`,
            slot,
            sessionLabel: SESSION_LABELS[slot.session] || "",
            isNewSession,
            cells,
        };
    });
}

export class TimetableGrid extends Component {
    static template = "tbu_scheduling.TimetableGrid";
    static components = { ControlPanel };

    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        this._requestToken = 0;

        const params = this.props.action?.params || {};
        const context = this.props.action?.context || {};
        const initialSemesterId = parsePositiveInt(
            params.semester_id ?? context.semester_id ?? context.default_semester_id
        );

        this.state = proxy({
            loading: true,
            errorMessage: "",
            viewMode: "week",
            semesterId: initialSemesterId,
            facultyId: false,
            roomKey: "",
            lecturerKey: "",
            weekDate: false,
            data: {
                semesters: [],
                selected_semester_id: false,
                selected_semester: false,
                rooms: [],
                lecturers: [],
                faculties: [],
                slots: [],
                weekdays: [],
                view_mode: "week",
                week_start: false,
                week_end: false,
                can_auto_schedule: false,
                entries: [],
                groups: [],
            },
        });

        onWillStart(async () => {
            await this.loadData();
        });
    }

    async loadData() {
        const token = ++this._requestToken;
        this.state.loading = true;
        this.state.errorMessage = "";
        try {
            const roomIdParam = parsePositiveInt(this.state.roomKey);
            const lecturerIdParam = parsePositiveInt(this.state.lecturerKey);
            const result = await this.orm.call(
                "tbu.class.schedule",
                "get_timetable_grid_data",
                [],
                {
                    semester_id: this.state.semesterId || false,
                    view_mode: this.state.viewMode,
                    room_id: roomIdParam || false,
                    lecturer_id: lecturerIdParam || false,
                    faculty_id: this.state.facultyId || false,
                    week_date: this.state.weekDate || false,
                }
            );
            if (token !== this._requestToken) {
                return;
            }
            this.state.data = result;
            if (!this.state.semesterId && result.selected_semester_id) {
                this.state.semesterId = result.selected_semester_id;
            }
        } catch (error) {
            if (token !== this._requestToken) {
                return;
            }
            this.state.errorMessage =
                error?.data?.message ||
                error?.message ||
                _t("Không thể tải dữ liệu thời khóa biểu.");
        } finally {
            if (token === this._requestToken) {
                this.state.loading = false;
            }
        }
    }

    get weekdays() {
        return this.state.data.weekdays || [];
    }

    get slots() {
        return this.state.data.slots || [];
    }

    get semesters() {
        return this.state.data.semesters || [];
    }

    get faculties() {
        return this.state.data.faculties || [];
    }

    get rooms() {
        return this.state.data.rooms || [];
    }

    get lecturers() {
        return this.state.data.lecturers || [];
    }

    /**
     * Filter entries on client side when roomKey / lecturerKey is a Safe-Label
     * string key (used by faculty_leader without room/lecturer M2O access).
     */
    get filteredEntries() {
        let entries = this.state.data.entries || [];
        if (this.state.roomKey && !parsePositiveInt(this.state.roomKey)) {
            entries = entries.filter((entry) => entry.room_key === this.state.roomKey);
        }
        if (this.state.lecturerKey && !parsePositiveInt(this.state.lecturerKey)) {
            entries = entries.filter((entry) => entry.lecturer_key === this.state.lecturerKey);
        }
        return entries;
    }

    get weekMatrixRows() {
        return buildMatrixRows(this.filteredEntries, this.slots, this.weekdays);
    }

    get displayGroups() {
        if (this.state.viewMode === "week") {
            return [];
        }
        const needRoomClientFilter = Boolean(
            this.state.roomKey && !parsePositiveInt(this.state.roomKey)
        );
        const needLecturerClientFilter = Boolean(
            this.state.lecturerKey && !parsePositiveInt(this.state.lecturerKey)
        );
        const rawGroups = this.state.data.groups || [];
        const groups = [];
        for (const group of rawGroups) {
            let groupEntries = group.entries || [];
            if (needRoomClientFilter) {
                groupEntries = groupEntries.filter(
                    (entry) => entry.room_key === this.state.roomKey
                );
            }
            if (needLecturerClientFilter) {
                groupEntries = groupEntries.filter(
                    (entry) => entry.lecturer_key === this.state.lecturerKey
                );
            }
            if (!groupEntries.length) {
                continue;
            }
            groups.push({
                key: group.key,
                label: group.label,
                code: group.code,
                count: groupEntries.length,
                rows: buildMatrixRows(groupEntries, this.slots, this.weekdays),
            });
        }
        return groups;
    }

    get weekRangeLabel() {
        if (!this.state.weekDate) {
            const sem = this.state.data.selected_semester;
            if (sem?.start_date && sem?.end_date) {
                return `Cả học kỳ (${formatDateVN(sem.start_date)} – ${formatDateVN(sem.end_date)})`;
            }
            return "Cả học kỳ";
        }
        const start = formatDateVN(this.state.data.week_start);
        const end = formatDateVN(this.state.data.week_end);
        return start && end ? `Tuần ${start} – ${end}` : this.state.weekDate;
    }

    get totalEntryCount() {
        return this.filteredEntries.length;
    }

    getStateLabel(state) {
        return STATE_LABELS[state] || state || "";
    }

    getCardClasses(entry) {
        const state = entry?.section_state || "draft";
        return `tbu_tt_card tbu_tt_state_${state}`;
    }

    getBadgeClasses(entry) {
        const state = entry?.section_state || "draft";
        return `badge tbu_tt_badge tbu_tt_badge_${state}`;
    }

    formatEntryTitle(entry) {
        const parts = [
            `${entry.course_code || ""} - ${entry.course_name || ""}`.trim(),
            entry.section_code ? `Lớp: ${entry.section_code}` : "",
            entry.room_code ? `Phòng: ${entry.room_code}` : "",
            entry.lecturer_name ? `GV: ${entry.lecturer_name}` : "",
            entry.slot_label || "",
            `Sĩ số: ${entry.enrolled_count ?? 0}/${entry.max_capacity ?? 0}`,
        ].filter(Boolean);
        return parts.join(" | ");
    }

    async setViewMode(mode) {
        if (this.state.viewMode === mode) {
            return;
        }
        this.state.viewMode = mode;
        await this.loadData();
    }

    async onChangeSemester(value) {
        this.state.semesterId = parsePositiveInt(value);
        this.state.roomKey = "";
        this.state.lecturerKey = "";
        this.state.weekDate = false;
        await this.loadData();
    }

    async onChangeFaculty(value) {
        this.state.facultyId = parsePositiveInt(value);
        await this.loadData();
    }

    async onChangeRoom(value) {
        const nextKey = value || "";
        const prevIsInt = Boolean(parsePositiveInt(this.state.roomKey));
        const nextIsInt = Boolean(parsePositiveInt(nextKey));
        this.state.roomKey = nextKey;
        if (prevIsInt || nextIsInt) {
            await this.loadData();
        }
    }

    async onChangeLecturer(value) {
        const nextKey = value || "";
        const prevIsInt = Boolean(parsePositiveInt(this.state.lecturerKey));
        const nextIsInt = Boolean(parsePositiveInt(nextKey));
        this.state.lecturerKey = nextKey;
        if (prevIsInt || nextIsInt) {
            await this.loadData();
        }
    }

    async onPrevWeek() {
        const baseDate = this.state.weekDate || this.state.data.week_start;
        const shifted = shiftDateString(baseDate, -7);
        if (!shifted) {
            return;
        }
        this.state.weekDate = shifted;
        await this.loadData();
    }

    async onNextWeek() {
        const baseDate = this.state.weekDate || this.state.data.week_start;
        const shifted = shiftDateString(baseDate, 7);
        if (!shifted) {
            return;
        }
        this.state.weekDate = shifted;
        await this.loadData();
    }

    async onWholeSemester() {
        if (!this.state.weekDate) {
            return;
        }
        this.state.weekDate = false;
        await this.loadData();
    }

    async onRefresh() {
        await this.loadData();
    }

    onClickAutoSchedule() {
        const additionalContext = {};
        if (this.state.semesterId) {
            additionalContext.default_semester_id = this.state.semesterId;
        }
        return this.actionService.doAction("tbu_scheduling.action_tbu_auto_schedule_wizard", {
            additionalContext,
        });
    }

    onClickEntry(entry) {
        if (!entry?.id) {
            return;
        }
        return this.actionService.doAction({
            type: "ir.actions.act_window",
            res_model: "tbu.class.schedule",
            res_id: entry.id,
            views: [[false, "form"]],
            target: "current",
        });
    }
}

registry.category("actions").add("tbu_scheduling.timetable_grid", TimetableGrid);
