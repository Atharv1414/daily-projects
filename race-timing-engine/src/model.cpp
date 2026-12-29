#include "rt/model.hpp"

#include <algorithm>
#include <stdexcept>

namespace rt {

const Mat* Course::find(MatId id) const {
    const auto it =
        std::find_if(mats.begin(), mats.end(), [id](const Mat& mat) { return mat.id == id; });
    return it == mats.end() ? nullptr : &*it;
}

const Mat& Course::start() const {
    if (mats.empty()) {
        throw std::logic_error("course has no mats");
    }
    return mats.front();
}

const Mat& Course::finish() const {
    if (mats.empty()) {
        throw std::logic_error("course has no mats");
    }
    return mats.back();
}

double Course::distance_metres() const {
    return mats.empty() ? 0.0 : mats.back().metres - mats.front().metres;
}

std::string_view to_string(ReviewFlag flag) {
    switch (flag) {
        case ReviewFlag::MissedMandatoryMat:
            return "missed a mandatory timing point";
        case ReviewFlag::ImpossiblePace:
            return "covered a segment faster than anyone can run";
        case ReviewFlag::PaceOutOfKeeping:
            return "a segment far faster than the rest of their race";
        case ReviewFlag::TimesOutOfOrder:
            return "timing points out of order";
        case ReviewFlag::ClonedTag:
            return "one chip appears to be on two runners";
        case ReviewFlag::SurplusRead:
            return "a read away from the runner's own crossing";
        case ReviewFlag::UntrustedMatClock:
            return "a mat clock could not be corrected";
        case ReviewFlag::FinishBeforeStart:
            return "finished before starting";
    }
    return "unknown";
}

bool holds_result(ReviewFlag flag) { return flag != ReviewFlag::SurplusRead; }

std::string_view to_string(ResultStatus status) {
    switch (status) {
        case ResultStatus::Finished:
            return "finished";
        case ResultStatus::DidNotFinish:
            return "DNF";
        case ResultStatus::DidNotStart:
            return "DNS";
        case ResultStatus::UnderReview:
            return "under review";
    }
    return "unknown";
}

std::string_view to_string(SplitSource source) {
    switch (source) {
        case SplitSource::Measured:
            return "measured";
        case SplitSource::Estimated:
            return "estimated";
        case SplitSource::Missing:
            return "missing";
    }
    return "unknown";
}

const Split* Result::split(MatId mat) const {
    const auto it = std::find_if(splits.begin(), splits.end(),
                                 [mat](const Split& split) { return split.mat == mat; });
    return it == splits.end() ? nullptr : &*it;
}

bool Result::official() const {
    return status == ResultStatus::Finished && !provisional &&
           std::none_of(flags.begin(), flags.end(),
                        [](ReviewFlag flag) { return holds_result(flag); });
}

bool Result::has_flag(ReviewFlag flag) const {
    return std::find(flags.begin(), flags.end(), flag) != flags.end();
}

}  // namespace rt
