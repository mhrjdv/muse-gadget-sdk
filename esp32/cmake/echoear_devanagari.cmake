# The native EchoEar caption renderer uses only HarfBuzz's OpenType shaper.
function(muse_echoear_devanagari target)
    include(FetchContent)
    FetchContent_Declare(echoear_harfbuzz
        URL https://codeload.github.com/harfbuzz/harfbuzz/tar.gz/refs/tags/10.4.0
        URL_HASH SHA256=0d25a3f74af4e8744700ac19050af5a80ae330378a5802a5cd71e523bb6fda1f
        SOURCE_SUBDIR unused)
    FetchContent_MakeAvailable(echoear_harfbuzz)
    set(hb "${echoear_harfbuzz_SOURCE_DIR}/src")
    set(art "${CMAKE_CURRENT_FUNCTION_LIST_DIR}/../avatar/echoear/devanagari")
    target_sources(${target} PRIVATE "${art}/caption.c" "${art}/muse_deva_16.c" "${hb}/harfbuzz.cc")
    target_include_directories(${target} PRIVATE "${hb}" "${art}")
    target_compile_definitions(${target} PRIVATE MUSE_ECHOEAR_DEVANAGARI=1)
    set_source_files_properties("${hb}/harfbuzz.cc" PROPERTIES
        COMPILE_DEFINITIONS "HB_TINY;HB_NO_SUBSET;HB_CONFIG_OVERRIDE_H=\"echoear-hb-config.h\""
        COMPILE_OPTIONS "-w;-Os;-fno-rtti;-fno-exceptions;-ffunction-sections;-fdata-sections")
endfunction()
